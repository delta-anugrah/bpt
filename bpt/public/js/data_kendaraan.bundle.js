// Data Kendaraan: the SPBE Gate data of one SPBE (visits and vehicles), from bpt.spbe.data, live per SPBE. The server
// scopes everything (Pertamina every SPBE, a MOR user its MOR's); this only draws. Every value goes in with textContent
// or .text(): `&`, quotes and backtick are stored by design (company names, reasons). Calls are silent: an error is one
// inline line, never a dialog (a kept screen).
frappe.provide("bpt.kendaraan");

const CSS = `
.bpt-kendaraan{padding:0 15px 24px}
.bpt-kendaraan .atas{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:4px 0 12px}
.bpt-kendaraan .atas select{max-width:360px}
.bpt-kendaraan .galat{color:var(--red-600)}
.bpt-kendaraan h4{font-size:var(--text-lg);font-weight:600;margin:20px 0 10px;color:var(--heading-color)}
.bpt-kendaraan .bungkus{overflow-x:auto;background:var(--card-bg);border:1px solid var(--border-color);
	border-radius:var(--border-radius-lg)}
.bpt-kendaraan table{width:100%;margin:0}
.bpt-kendaraan th{color:var(--text-muted);font-weight:500;white-space:nowrap}
.bpt-kendaraan td,.bpt-kendaraan th{padding:8px 12px;border-top:1px solid var(--border-color);font-size:var(--text-sm)}
.bpt-kendaraan tr:first-child th{border-top:0}
.bpt-kendaraan .kosong{color:var(--text-muted);padding:24px;text-align:center}
.bpt-kendaraan td:first-child{white-space:nowrap}
.bpt-kendaraan .tab{display:flex;gap:4px;margin:16px 0 10px;border-bottom:1px solid var(--border-color)}
.bpt-kendaraan .tab button{background:none;border:0;border-bottom:2px solid transparent;padding:8px 14px;
	font-size:var(--text-md);font-weight:500;color:var(--text-muted);margin-bottom:-1px}
.bpt-kendaraan .tab button.aktif{color:var(--heading-color);border-bottom-color:var(--primary)}
.bpt-kendaraan .tab .n{color:var(--text-muted);font-weight:400;margin-left:4px}
.bpt-kendaraan .dok{color:var(--primary);cursor:pointer;text-decoration:underline;text-underline-offset:2px}
.bpt-dok-detail table{width:100%}.bpt-dok-detail td{padding:6px 8px;border-top:1px solid var(--border-color);font-size:var(--text-sm)}
.bpt-dok-detail td:first-child{color:var(--text-muted);width:40%}.bpt-dok-detail h5{margin:16px 0 6px;font-weight:600}`;
const STATUS_DOK = { OPEN: "Terbuka", IN_USE: "Sedang dipakai", CONSUMED: "Selesai", CANCELLED: "Batal" };
// the gate's hold codes (spbe-gate) and override actions in plain words; an unknown code is shown as sent
const HOLD = {
	QTY_MISMATCH: "Selisih jumlah",
	LICENSE_EXPIRED: "SIM awak kedaluwarsa",
	DOCUMENT_NOT_FOUND: "Dokumen tidak ditemukan",
	DOC_NOT_FOUND: "Dokumen tidak ditemukan",
	VEHICLE_BLOCKED: "Kendaraan diblokir",
	PRODUCT_MISMATCH: "Produk tidak sesuai",
	VEHICLE_COMPANY_MISMATCH: "Kendaraan bukan milik perusahaan",
	UNLOADING_INCOMPLETE: "Bongkar belum selesai",
	QC_MISSING: "QC belum dilakukan",
	KIR_EXPIRED: "KIR kedaluwarsa",
	FACE_MISMATCH: "Wajah tidak cocok",
};
const AKSI = { ALLOW: "Diizinkan", REJECT: "Ditolak" };
const KEADAAN = { IN_SITE: "Di dalam", COMPLETED: "Selesai", CANCELLED: "Batal" };
const JENIS = { SKID_TANK: "Skid tank", AGENT_TRUCK: "Truk agen" };
const STATUS = { ACTIVE: "Aktif", BLOCKED: "Diblokir" };
const waktu = (s) => (s ? frappe.datetime.str_to_user(s) : "");
const tanggal = (s) => (s ? frappe.datetime.str_to_user(s) : "");
// gate in to gate out; a truck still inside counts up to now (stored times are the system zone, as system_datetime)
function durasi(k) {
	const ujung = k.gate_out_at || (k.state === "IN_SITE" ? frappe.datetime.system_datetime() : null);
	if (!k.gate_in_at || !ujung) return "";
	const ms = frappe.datetime.str_to_obj(ujung) - frappe.datetime.str_to_obj(k.gate_in_at);
	const m = Math.max(0, Math.round(ms / 60000));
	return m < 60 ? `${m} menit` : `${Math.floor(m / 60)} jam ${m % 60} menit`;
}

bpt.kendaraan.pasang = function (page, wrapper) {
	if (!document.getElementById("bpt-kendaraan-css"))
		$(`<style id="bpt-kendaraan-css">${CSS}</style>`).appendTo(document.head);
	const isi = $(`<div class="bpt-kendaraan">
		<div class="atas"><select class="form-control input-sm pilih-spbe"></select><span class="galat"></span></div>
		<div class="tab"><button data-tab="kunjungan" class="aktif">Kunjungan<span class="n"></span></button>
			<button data-tab="kendaraan">Kendaraan<span class="n"></span></button></div>
		<div class="bungkus kunjungan"></div><div class="bungkus kendaraan" style="display:none"></div></div>`).appendTo(page.main);
	// the P mark until the data is in (Abel 2026-11-19): first load and a switch to another SPBE
	const memuat = () => isi.find(".bungkus").html('<div class="bpt-memuat">Memuat…</div>');
	memuat();
	isi.find(".tab button").on("click", function () {
		const t = this.dataset.tab;
		isi.find(".tab button").removeClass("aktif");
		$(this).addClass("aktif");
		isi.find(".bungkus.kunjungan").toggle(t === "kunjungan");
		isi.find(".bungkus.kendaraan").toggle(t === "kendaraan");
	});
	const pilihan = isi.find(".pilih-spbe");
	const galat = isi.find(".galat");
	let pilih = null; // the SPBE shown, whose doc room we join
	let giliran = 0; // only the newest answer is drawn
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

	function tabel(sel, kolom, baris) {
		const t = document.createElement("table");
		const kepala = t.insertRow();
		for (const k of kolom) {
			const th = document.createElement("th");
			th.textContent = k;
			kepala.appendChild(th);
		}
		for (const b of baris) {
			const tr = t.insertRow();
			for (const v of b) {
				const td = tr.insertCell();
				if (v instanceof Node) td.appendChild(v);
				else if (v === null || v === undefined || v === "") td.appendChild(kosong());
				else td.textContent = v;
			}
		}
		const tempat = isi.find(sel).empty();
		if (!baris.length) tempat.append($('<div class="kosong"></div>').text("Belum ada data."));
		else tempat.append(t);
	}

	// a document's detail in a dialog, every value through textContent (company names keep `&` and quotes)
	function detail(k) {
		const kotak = document.createElement("div");
		kotak.className = "bpt-dok-detail";
		const tabelKV = (baris) => {
			const t = document.createElement("table");
			for (const [a, b] of baris) {
				const tr = t.insertRow();
				tr.insertCell().textContent = a;
				if (b instanceof Node) tr.insertCell().appendChild(b);
				else if (b === null || b === undefined || b === "") tr.insertCell().appendChild(kosong());
				else tr.insertCell().textContent = b;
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
	const pil = (teks) => (teks ? bpt.warna.elemen(teks) : "");
	function override(daftar) {
		if (!daftar.length) return "";
		const kotak = document.createElement("span");
		kotak.className = "bpt-pil-banyak";
		for (const o of daftar) {
			const aksi = AKSI[o.action] || o.action;
			kotak.appendChild(bpt.warna.elemen(`${HOLD[o.hold_code] || o.hold_code}: ${aksi}`, bpt.warna.warna(aksi)));
		}
		return kotak;
	}

	function selDokumen(k) {
		const teks = [k.document_type, k.document_number].filter(Boolean).join(" ");
		if (!teks) return "";
		const a = document.createElement("span");
		a.className = "dok";
		a.textContent = teks;
		a.onclick = () => detail(k);
		return a;
	}

	function gambar(d) {
		const daftar = d.spbe || [];
		pilihan.empty();
		for (const s of daftar)
			pilihan.append($("<option></option>").val(s.name).text(`${s.nama_spbe || s.name} (${s.mor || "-"})`));
		if (!daftar.length) pilihan.append($("<option></option>").val("").text("Belum ada SPBE"));
		pilihan.val(d.pilih || "");
		tabel(
			".kunjungan",
			["Plat", "Perusahaan", "Pengemudi", "Jenis", "Status", "Masuk", "Keluar", "Durasi", "Dokumen", "Hold/Override"],
			(d.kunjungan || []).map((k) => [
				k.plate,
				k.company_name,
				k.driver_name,
				JENIS[k.vehicle_type] || k.vehicle_type,
				pil(KEADAAN[k.state] || k.state),
				waktu(k.gate_in_at),
				waktu(k.gate_out_at),
				durasi(k),
				selDokumen(k),
				override(k.override || []),
			])
		);
		tabel(
			".kendaraan",
			["Plat", "Perusahaan", "Jenis", "Status", "KIR berlaku"],
			(d.kendaraan || []).map((k) => [
				k.plate_display,
				k.company_name,
				JENIS[k.type] || k.type,
				pil(STATUS[k.status] || k.status),
				tanggal(k.kir_valid_until),
			])
		);
		isi.find('.tab [data-tab="kunjungan"] .n').text(`(${(d.kunjungan || []).length})`);
		isi.find('.tab [data-tab="kendaraan"] .n').text(`(${(d.kendaraan || []).length})`);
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
				galat.text("");
				const baru = r.message.pilih || null;
				if (baru !== pilih) {
					keluar();
					pilih = baru;
					masuk();
				}
				gambar(r.message);
			},
			error: () => nomor === giliran && galat.text("Data belum bisa dimuat."),
		});
	}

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
