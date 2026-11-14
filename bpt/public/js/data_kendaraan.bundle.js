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
.bpt-kendaraan .kosong{color:var(--text-muted);padding:24px;text-align:center}`;
const KEADAAN = { IN_SITE: "Di dalam", COMPLETED: "Selesai", CANCELLED: "Batal" };
const JENIS = { SKID_TANK: "Skid tank", AGENT_TRUCK: "Truk agen" };
const STATUS = { ACTIVE: "Aktif", BLOCKED: "Diblokir" };
const waktu = (s) => (s ? frappe.datetime.str_to_user(s) : "");
const tanggal = (s) => (s ? frappe.datetime.str_to_user(s) : "");

bpt.kendaraan.pasang = function (page, wrapper) {
	if (!document.getElementById("bpt-kendaraan-css"))
		$(`<style id="bpt-kendaraan-css">${CSS}</style>`).appendTo(document.head);
	const isi = $(`<div class="bpt-kendaraan">
		<div class="atas"><select class="form-control input-sm pilih-spbe"></select><span class="galat"></span></div>
		<h4>Kunjungan</h4><div class="bungkus kunjungan"></div>
		<h4>Kendaraan</h4><div class="bungkus kendaraan"></div></div>`).appendTo(page.main);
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
			for (const v of b) tr.insertCell().textContent = v ?? "";
		}
		const tempat = isi.find(sel).empty();
		if (!baris.length) tempat.append($('<div class="kosong"></div>').text("Belum ada data."));
		else tempat.append(t);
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
			["Plat", "Perusahaan", "Jenis", "Status", "Masuk", "Keluar", "Dokumen", "Hold/Override"],
			(d.kunjungan || []).map((k) => [
				k.plate,
				k.company_name,
				JENIS[k.vehicle_type] || k.vehicle_type,
				KEADAAN[k.state] || k.state,
				waktu(k.gate_in_at),
				waktu(k.gate_out_at),
				[k.document_type, k.document_number].filter(Boolean).join(" "),
				(k.override || []).map((o) => `${o.hold_code}: ${o.action}`).join(", "),
			])
		);
		tabel(
			".kendaraan",
			["Plat", "Perusahaan", "Jenis", "Status", "KIR berlaku"],
			(d.kendaraan || []).map((k) => [
				k.plate_display,
				k.company_name,
				JENIS[k.type] || k.type,
				STATUS[k.status] || k.status,
				tanggal(k.kir_valid_until),
			])
		);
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
