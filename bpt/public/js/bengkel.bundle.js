// Bengkel (page `bengkel`, cloud only, System Manager; bpt/bengkel.py, Abel 2026-11-06): our team registers a
// bengkel (a BPT company) and later its owner and PCs, from Desk instead of the server's terminal. The server
// judges everything; this draws what `daftar` returns and calls the POST methods.
// - No error dialog: every call is silent; a `Salah` names its field in the response key `bpt_salah` and its text
//   goes under that field, anything else into the dialog's or the screen's own error line.
// - A secret (a temporary password, a PC's one-time activation code with its QR) shows once, in a dialog that
//   closes only by its own button, and is dropped (variable and DOM) when it closes. Typed passwords travel as
//   `pwd_sementara` and are never logged.
// - A PC is added with `bpt.perangkat.tambah` (a dotted name goes as is; a bare one is `bpt.bengkel.<name>`): a PC
//   Mesin on a bengkel's row, a PC SPBE on a SPBE (`lokasi`, picked from `daftar().spbe`); SPBE PCs list in their
//   own "PC SPBE" section (`pc_spbe`), since they belong to no bengkel.
// - Every name is escaped (`esc`) or written with .text()/.val().
frappe.provide("bpt.bengkel");

const M = "bpt.bengkel.";
const KUNCI_SALAH = "bpt_salah"; // bengkel.KUNCI_SALAH
const KOP_RAHASIA = "SIMPAN SEKARANG, tidak ditampilkan lagi"; // pasang.KOP_RAHASIA
const LAIN = "__lain__"; // the pick's "PT lain (ketik)"
const PAKET = ["Pro", "Max"];
const JENIS_PC = ["Mesin", "SPBE"]; // perangkat.JENIS
const MOR = [1, 2, 3, 4, 5, 6, 7, 8].map((n) => ({ value: String(n), label: `MOR ${n}` }));
const SANDI = ["Acak", "Ketik sendiri"];
const esc = (s) => frappe.utils.escape_html(String(s ?? ""));
const waktu = (s) => (s ? frappe.datetime.str_to_user(s) : "belum pernah");
const jam = (s) => String(s ?? "").slice(11, 16); // "YYYY-MM-DD HH:MM:SS" -> "HH:MM"
const tanggal = (s) => (s ? frappe.datetime.str_to_user(String(s).slice(0, 10), false, true) : "");
const POLA_QR = /^[A-Za-z0-9+/=]+$/; // a base64 SVG: nothing else goes into the img's src

const CSS = `
.bpt-bengkel{padding:0 15px 24px}
.bpt-bengkel .galat{color:var(--red-600);margin:8px 0;min-height:1.2em}
.bpt-bengkel .peringatan{background:var(--yellow-50, #fffbeb);color:var(--yellow-800, #92400e);border:1px solid var(--yellow-200, #fde68a);border-radius:var(--border-radius);padding:8px 12px;margin:8px 0}
.bpt-bengkel table{width:100%;background:var(--card-bg);border:1px solid var(--border-color);border-radius:var(--border-radius-lg)}
.bpt-bengkel th,.bpt-bengkel td{padding:8px 12px;border-bottom:1px solid var(--border-color);vertical-align:top}
.bpt-bengkel th{color:var(--text-muted);font-weight:500;font-size:var(--text-sm)}
.bpt-bengkel td.aksi{white-space:nowrap;text-align:right}
.bpt-bengkel td.aksi .btn{margin:0 0 4px 4px}
.bpt-bengkel tr.mati td:not(.aksi){opacity:.55}
.bpt-bengkel .pc{margin-bottom:6px}
.bpt-bengkel .pc.dicabut{opacity:.55}
.bpt-bengkel .pc .btn{margin-left:4px}
.bpt-bengkel .spbe{margin-top:16px}
.bpt-bengkel .spbe h5 .btn{margin-left:8px}
.bpt-bengkel .chip{display:inline-block;padding:0 6px;border-radius:var(--border-radius-full, 999px);background:var(--yellow-100, #fef3c7);color:var(--yellow-800, #92400e);font-size:var(--text-xs);font-weight:500}
.bpt-bengkel .chip.aktif{background:var(--green-100, #dcfce7);color:var(--green-800, #166534)}
.bpt-bengkel .chip.dicabut{background:var(--gray-200, #e5e7eb);color:var(--gray-700, #374151)}
.bpt-bengkel .lencana{display:inline-block;margin-left:6px;padding:0 6px;border-radius:var(--border-radius-full, 999px);background:var(--red-100, #fee2e2);color:var(--red-700, #b91c1c);font-size:var(--text-xs);font-weight:500}
.bpt-bengkel .pesan{color:var(--text-muted);padding:40px 0;text-align:center}
.bpt-bengkel select.paket{width:auto;min-width:72px}
.bpt-bengkel-dialog .bpt-salah{color:var(--red-600);font-size:var(--text-sm);margin-top:4px}
.bpt-bengkel-dialog input[data-fieldname=singkatan],.bpt-bengkel-dialog input[data-fieldname=kode]{text-transform:uppercase}
.bpt-rahasia .kop{font-weight:600;color:var(--red-600);margin-bottom:8px}
.bpt-rahasia input{font-family:var(--font-stack-monospace, monospace)}
.bpt-rahasia img.qr{display:block;width:200px;height:200px;margin:0 auto 12px}
@media (max-width:767px){.bpt-bengkel{overflow-x:auto}}`;

// Frappe's error callback gets the parsed body of a 417 and nothing for a 403 (the PermissionError handler runs
// first with the body): the server's message and, for a `Salah`, its field
function galatDari(r, bawaan) {
	const e = new Error(bawaan);
	try {
		let o = r;
		if (typeof o === "string") o = JSON.parse(o);
		if (o?.responseText && !o._server_messages) o = JSON.parse(o.responseText);
		if (o && typeof o[KUNCI_SALAH] === "string") e.field = o[KUNCI_SALAH];
		const m = JSON.parse(o?._server_messages || "[]")[0];
		const t = m && frappe.utils.html2text(JSON.parse(m).message);
		if (t) e.message = t;
	} catch (x) {}
	return e;
}

function panggil(metode, args, tipe = "POST") {
	return new Promise((selesai, gagal) =>
		frappe.call({
			method: metode.includes(".") ? metode : M + metode,
			type: tipe,
			args,
			silent: true, // the screen says what went wrong itself
			callback: (r) => selesai(r.message),
			error_handlers: { PermissionError: (r) => gagal(galatDari(r, "Tidak diizinkan.")) },
			error: (r) => gagal(galatDari(r, "Tidak berhasil. Coba lagi.")),
		})
	);
}

// A dialog whose errors go under the field the server named, or into its own error line
function dialog(opsi) {
	const d = new frappe.ui.Dialog({
		...opsi,
		fields: [...opsi.fields, { fieldname: "galat_form", fieldtype: "HTML", options: '<div class="bpt-salah galat-form"></div>' }],
	});
	d.$wrapper.addClass("bpt-bengkel-dialog");
	d.salah = (e) => {
		d.$wrapper.find(".bpt-salah.di-field").remove();
		d.$wrapper.find(".galat-form").text("");
		if (!e) return;
		const f = e.field && d.fields_dict[e.field];
		if (f && f.df.fieldtype !== "HTML" && !f.df.hidden) {
			$('<div class="bpt-salah di-field"></div>').text(e.message).appendTo(f.$wrapper);
		} else {
			d.$wrapper.find(".galat-form").text(e.message);
		}
	};
	// one action at a time: a double click sends nothing twice
	d.kirim = async (fn) => {
		const btn = d.get_primary_btn();
		if (btn.prop("disabled")) throw new Error("sibuk"); // swallowed by the caller, nothing drawn
		btn.prop("disabled", true);
		d.salah();
		try {
			return await fn();
		} catch (e) {
			// a refused submit (a weak typed pwd_sementara) must not leave the form in request.js's memory either
			frappe.last_request = null;
			frappe.last_response = null;
			d.salah(e);
			btn.prop("disabled", false);
			throw e;
		}
	};
	return d;
}

// "Acak" (the server makes one) or "Ketik sendiri" (sent as pwd_sementara)
const FIELD_SANDI = [
	{ fieldname: "cara_sandi", label: "Sandi sementara", fieldtype: "Select", options: SANDI.join("\n"), default: "Acak", reqd: 1 },
	{
		fieldname: "pwd_sementara",
		label: "Sandi",
		fieldtype: "Password",
		description: "Minimal 10 karakter, tidak mudah ditebak.",
		depends_on: "eval:doc.cara_sandi=='Ketik sendiri'",
		mandatory_depends_on: "eval:doc.cara_sandi=='Ketik sendiri'",
	},
];
const sandiDari = (v) => (v.cara_sandi === "Ketik sendiri" && v.pwd_sementara ? v.pwd_sementara : null);

// The secret, once. Resolves when its own button closes it; Esc, the backdrop and the X do nothing.
// `qr`: a base64 SVG drawn above the text (an activation code), only when it is nothing but base64 characters.
function tampilRahasia({ judul, untuk, nilai, qr }) {
	return new Promise((selesai) => {
		let rahasia = nilai;
		let boleh = false;
		const d = new frappe.ui.Dialog({
			title: judul,
			static: true,
			fields: [{ fieldname: "isi", fieldtype: "HTML" }],
			primary_action_label: "Tutup",
			primary_action: () => {
				boleh = true;
				d.hide();
			},
		});
		const isi = $(`<div class="bpt-rahasia"><div class="kop"></div><p class="untuk"></p>
			<input class="form-control" readonly></div>`);
		isi.find(".kop").text(KOP_RAHASIA);
		isi.find(".untuk").text(untuk);
		if (typeof qr === "string" && POLA_QR.test(qr)) {
			$('<img class="qr" alt="QR kode aktivasi">').attr("src", "data:image/svg+xml;base64," + qr).insertBefore(isi.find("input"));
		}
		isi.find("input").val(rahasia).on("focus", function () {
			this.select();
		});
		d.fields_dict.isi.$wrapper.append(isi);
		d.add_custom_action("Salin", () => {
			frappe.utils.copy_to_clipboard(rahasia);
		});
		const tutup = d.hide.bind(d);
		d.hide = () => boleh && tutup();
		d.onhide = () => {
			rahasia = nilai = qr = null; // the img goes with the dialog's DOM below
			// request.js keeps the last response (the secret) in frappe.last_response and the last request's form (a
			// typed pwd_sementara) in frappe.last_request: neither waits there for the next call
			frappe.last_response = null;
			frappe.last_request = null;
			d.$wrapper.remove();
			selesai();
		};
		d.show();
	});
}

bpt.bengkel.pasang = function (page) {
	if (!document.getElementById("bpt-bengkel-css")) $(`<style id="bpt-bengkel-css">${CSS}</style>`).appendTo(document.head);
	const isi = $('<div class="bpt-bengkel"><div class="peringatan" hidden></div><div class="galat"></div><div class="tabel"></div></div>').appendTo(
		page.main
	);
	const galat = (e) => isi.find(".galat").text(e ? e.message : "");
	let data = { bengkel: [], terdaftar: [], mesin_aktif: true };

	async function muat() {
		isi.find(".tabel").html('<div class="pesan">Memuat…</div>');
		try {
			data = (await panggil("daftar", {}, "GET")) || data;
		} catch (e) {
			isi.find(".tabel").html("");
			return galat(e);
		}
		galat();
		isi.find(".peringatan").prop("hidden", !!data.mesin_aktif).text("Aktivasi PC belum aktif di server ini.");
		const baris = data.bengkel || [];
		const tabel = baris.length
			? `<table><thead><tr><th>PT</th><th>Singkatan</th><th>MOR</th><th>Paket</th><th>Pemilik</th><th>Operator</th><th>PC</th><th></th></tr></thead><tbody>${baris
					.map((b, i) => barisHtml(b, i))
					.join("")}</tbody></table>`
			: '<div class="pesan">Belum ada bengkel.</div>';
		isi.find(".tabel").html(tabel + bagianSpbe());
	}

	// a SPBE PC belongs to a SPBE, not a bengkel (Phase 4): its own section under the table, with its own button
	function bagianSpbe() {
		const pcs = data.pc_spbe || [];
		const daftarPc = pcs.length
			? pcs.map((p) => pcHtml(p, `${esc(p.nama)} · SPBE ${esc(p.spbe || "-")}`)).join("")
			: '<span class="text-muted">Belum ada</span>';
		return `<div class="spbe"><h5>PC SPBE <button class="btn btn-xs btn-default" data-a="pcspbe">Tambah PC SPBE</button></h5>${daftarPc}</div>`;
	}

	const chip = (p) =>
		p.status === "Aktif"
			? '<span class="chip aktif">Aktif</span>'
			: p.status === "Dicabut"
			? '<span class="chip dicabut">Dicabut</span>'
			: `<span class="chip">${esc(p.status)}</span>${
					!p.kode_berlaku_sampai
						? ""
						: // both stamps are the system's zone, "YYYY-MM-DD HH:MM:SS": they compare as text
						String(p.kode_berlaku_sampai).slice(0, 19) < frappe.datetime.system_datetime()
						? ' <span class="text-muted small">Kode habis</span>'
						: ` <span class="text-muted small">sampai ${esc(jam(p.kode_berlaku_sampai))}</span>`
			  }`;
	const rinci = (p) =>
		[
			p.sertifikat_sampai ? `sertifikat s.d. ${tanggal(p.sertifikat_sampai)}` : "",
			`lapor ${waktu(p.terakhir_lapor)}`,
			`antrian ${p.antrian ?? 0}`,
			p.karantina > 0 ? `karantina ${p.karantina}` : "",
		]
			.filter(Boolean)
			.map(esc)
			.join(" · ");
	// one PC: `judul` is already escaped
	const pcHtml = (p, judul) =>
		`<div class="pc${p.status === "Dicabut" ? " dicabut" : ""}"><div>${judul} ${chip(p)}${
			p.status === "Dicabut" ? "" : `<button class="btn btn-xs btn-default" data-a="cabut" data-pc="${esc(p.nama)}">Cabut</button>`
		}</div><div class="text-muted small">${rinci(p)}</div></div>`;

	function barisHtml(b, i) {
		const pemilik = (b.pemilik || []).length
			? b.pemilik
					.map(
						(p) => `<div>${esc(p.email)}${p.sandi_sementara ? ' <span class="text-muted small">(belum login)</span>' : ""}${
							p.aktif ? "" : ' <span class="text-muted small">(nonaktif)</span>'
						}</div>`
					)
					.join("")
			: '<span class="text-muted">Belum ada</span>';
		const pc = (b.pc || []).length
			? b.pc.map((p) => pcHtml(p, `${esc(p.nama)} · ${esc(p.jenis)}`)).join("")
			: '<span class="text-muted">Belum ada</span>';
		const paket = `<select class="form-control input-xs paket" data-i="${i}">${PAKET.map(
			(p) => `<option value="${p}"${b.paket === p ? " selected" : ""}>${p}</option>`
		).join("")}</select>`;
		const aktifPemilik = (b.pemilik || []).some((p) => p.aktif);
		const tombol = (a, label) => `<button class="btn btn-xs btn-default" data-a="${a}" data-i="${i}">${label}</button>`;
		const aksi = b.nonaktif
			? tombol("aktifkan", "Aktifkan")
			: [
					aktifPemilik ? tombol("reset", "Reset OTP Pemilik") : tombol("pemilik", "Tambah Pemilik"),
					tombol("pc", "Tambah PC"),
					tombol("nonaktifkan", "Nonaktifkan"),
			  ].join("");
		return `<tr class="${b.nonaktif ? "mati" : ""}">
			<td>${esc(b.company)}${b.nonaktif ? '<span class="lencana">Nonaktif</span>' : ""}<div class="text-muted small">${esc(b.kode)}${
			b.kota ? " · " + esc(b.kota) : ""
		}</div></td>
			<td>${esc(b.singkatan)}</td><td>${b.mor ? "MOR " + esc(b.mor) : ""}</td><td>${paket}</td>
			<td>${pemilik}</td><td>${esc(b.operator ?? 0)}</td><td>${pc}</td><td class="aksi">${aksi}</td></tr>`;
	}

	// ---------- Bengkel Baru, then Pemilik, then PC ----------

	function bengkelBaru() {
		const daftar = Object.fromEntries((data.terdaftar || []).map((t) => [t.nama, t]));
		let dariDaftar = false;
		let kodeSendiri = false;
		const d = dialog({
			title: "Bengkel Baru",
			fields: [
				{
					fieldname: "pilih",
					label: "PT dari daftar Pertamina",
					fieldtype: "Autocomplete",
					description: "Ketik untuk mencari. PT yang belum ada di daftar: pilih \"PT lain (ketik)\".",
					options: [
						{ label: "PT lain (ketik)", value: LAIN },
						// Autocomplete writes labels as HTML: escaped
						...(data.terdaftar || []).map((t) => ({ label: esc(t.nama), value: t.nama, description: esc(`MOR ${t.mor}${t.kota ? " · " + t.kota : ""}`) })),
					],
					onchange: () => pilih(d.get_value("pilih")),
				},
				{ fieldname: "nama_pt", label: "Nama PT", fieldtype: "Data", reqd: 1 },
				{ fieldname: "singkatan", label: "Singkatan", fieldtype: "Data", reqd: 1, description: "2 sampai 5 huruf besar atau angka, misal SMD." },
				{ fieldname: "kode", label: "Kode BPT", fieldtype: "Data", reqd: 1, description: "Bawaan: sama dengan singkatan." },
				{ fieldname: "mor", label: "MOR", fieldtype: "Select", options: [{ value: "", label: "" }, ...MOR], reqd: 1 },
				{ fieldname: "kol", fieldtype: "Column Break" },
				{ fieldname: "lintang", label: "Lintang", fieldtype: "Data", reqd: 1, description: "Contoh -6.9" },
				{ fieldname: "bujur", label: "Bujur", fieldtype: "Data", reqd: 1, description: "Contoh 107.6" },
				{ fieldname: "paket", label: "Paket", fieldtype: "Select", options: PAKET.join("\n"), default: "Max", reqd: 1 },
				{ fieldname: "kota", label: "Kota", fieldtype: "Data" },
				{ fieldname: "wilayah", label: "Wilayah", fieldtype: "Data" },
				{ fieldname: "bagian", fieldtype: "Section Break" },
			],
			size: "large",
			primary_action_label: "Buat",
			primary_action: (v) =>
				d
					.kirim(() =>
						panggil("buat_bengkel", {
							nama_pt: v.nama_pt,
							singkatan: String(v.singkatan || "").toUpperCase(),
							kode: String(v.kode || "").toUpperCase(),
							mor: v.mor,
							lintang: v.lintang,
							bujur: v.bujur,
							paket: v.paket,
							kota: v.kota || "",
							wilayah: v.wilayah || "",
							dari_daftar: dariDaftar ? 1 : 0,
						})
					)
					.then(async (h) => {
						d.hide();
						frappe.show_alert({ message: `Bengkel ${esc(h.company)} dibuat.`, indicator: "green" });
						muat();
						const b = { company: h.company, plant_floor: h.plant_floor, kode: String(v.kode || "").toUpperCase() };
						await formPemilik(b, true);
						await formPc(b, true);
						muat();
					})
					.catch(() => {}),
		});

		function pilih(nilai) {
			const t = daftar[nilai];
			if (t) {
				dariDaftar = true;
				d.set_values({
					nama_pt: t.nama,
					mor: t.mor ? String(t.mor) : "",
					kota: t.kota || "",
					lintang: t.lat ?? "",
					bujur: t.lon ?? "",
				});
				d.set_df_property("nama_pt", "read_only", 1);
			} else {
				if (dariDaftar) d.set_value("nama_pt", "");
				dariDaftar = false;
				d.set_df_property("nama_pt", "read_only", 0);
			}
		}

		d.show();
		d.fields_dict.singkatan.$input.on("input", function () {
			if (!kodeSendiri) d.set_value("kode", this.value.toUpperCase());
		});
		d.fields_dict.kode.$input.on("input", () => (kodeSendiri = true));
	}

	// Resolves when done, skipped or closed. `lewati`: the wizard's "Lewati".
	function formPemilik(b, lewati = false) {
		return new Promise((selesai) => {
			let hasil = null;
			const d = dialog({
				title: `Pemilik: ${esc(b.company)}`, // Dialog.set_title writes .html()
				fields: [
					{ fieldname: "nama", label: "Nama", fieldtype: "Data", reqd: 1 },
					{ fieldname: "email", label: "Surel / Email", fieldtype: "Data", options: "Email", reqd: 1 },
					...FIELD_SANDI,
				],
				primary_action_label: "Simpan",
				primary_action: (v) =>
					d
						.kirim(() => panggil("buat_pemilik", { plant_floor: b.plant_floor, email: v.email, nama: v.nama, pwd_sementara: sandiDari(v) }))
						.then((pw) => {
							hasil = { email: v.email, pw };
							d.hide();
						})
						.catch(() => {}),
				secondary_action_label: lewati ? "Lewati" : "Batal",
				secondary_action: () => d.hide(),
			});
			d.onhide = async () => {
				d.$wrapper.remove(); // the typed password with it
				if (hasil) {
					await tampilRahasia({ judul: "Sandi Sementara Pemilik", untuk: `Sandi sementara untuk ${hasil.email}. Berlaku 24 jam, wajib diganti saat masuk pertama.`, nilai: hasil.pw });
					hasil = null;
					muat();
				}
				selesai();
			};
			d.show();
		});
	}

	function resetPemilik(b) {
		const pemilik = (b.pemilik || []).filter((p) => p.aktif);
		let hasil = null;
		const d = dialog({
			title: `Reset OTP Pemilik: ${esc(b.company)}`,
			fields: [
				{
					fieldname: "email",
					label: "Pemilik",
					fieldtype: "Select",
					options: pemilik.map((p) => ({ value: p.email, label: esc(p.email) })),
					default: pemilik[0]?.email,
					reqd: 1,
				},
				{ fieldname: "catatan", fieldtype: "HTML", options: '<p class="text-muted small">OTP lama dilupakan dan sesinya diakhiri. Saat masuk dengan sandi sementara, kode QR baru muncul di layar login.</p>' },
				...FIELD_SANDI,
			],
			primary_action_label: "Reset",
			primary_action: (v) =>
				d
					.kirim(() => panggil("reset_pemilik", { email: v.email, pwd_sementara: sandiDari(v) }))
					.then((pw) => {
						hasil = { email: v.email, pw };
						d.hide();
					})
					.catch(() => {}),
			secondary_action_label: "Batal",
			secondary_action: () => d.hide(),
		});
		d.onhide = async () => {
			d.$wrapper.remove();
			if (hasil) {
				await tampilRahasia({ judul: "Sandi Sementara Pemilik", untuk: `Sandi sementara untuk ${hasil.email}. Berlaku 24 jam, wajib diganti saat masuk pertama.`, nilai: hasil.pw });
				hasil = null;
				muat();
			}
		};
		d.show();
	}

	// A PC (a machine's or a SPBE's): the cloud makes a one-time code, shown once as a QR and as text. No key, no
	// rotation: to replace a PC, "Cabut" it and add another. Resolves when done, skipped or closed.
	// `b` null: the PC SPBE section's button (jenis SPBE only). A PC SPBE belongs to the SPBE picked in `lokasi`
	// (Phase 4); a PC Mesin to the row's bengkel.
	function formPc(b, lewati = false) {
		return new Promise((selesai) => {
			let hasil = null;
			const spbe = (data.spbe || []).map((s) => ({
				value: s.nama,
				label: esc(`${s.nama} · ${s.nama_spbe} · ${s.mor}`), // Frappe's Select writes labels with .html()
			}));
			const d = dialog({
				title: b ? `PC: ${esc(b.company)}` : "PC SPBE",
				fields: [
					{
						fieldname: "jenis",
						label: "Jenis PC",
						fieldtype: "Select",
						options: (b ? JENIS_PC : ["SPBE"]).join("\n"),
						default: b ? "Mesin" : "SPBE",
						read_only: b ? 0 : 1,
						reqd: 1,
					},
					{
						fieldname: "lokasi",
						label: "SPBE",
						fieldtype: "Select",
						options: spbe,
						depends_on: "eval:doc.jenis=='SPBE'", // none picked: the server's "SPBE tidak ada." under it, no dialog
						description: spbe.length ? "" : "Belum ada SPBE. Tambahkan dulu di daftar SPBE.",
					},
				],
				primary_action_label: "Buat kode",
				primary_action: (v) =>
					d
						.kirim(() =>
							panggil("bpt.perangkat.tambah", { lokasi: v.jenis === "SPBE" ? v.lokasi || "" : b.plant_floor, jenis: v.jenis })
						)
						.then((h) => {
							hasil = { ...h, jenis: v.jenis };
							d.hide();
						})
						.catch(() => {}),
				secondary_action_label: lewati ? "Lewati" : "Batal",
				secondary_action: () => d.hide(),
			});
			d.onhide = async () => {
				d.$wrapper.remove();
				if (hasil) {
					const h = hasil;
					hasil = null;
					await tampilRahasia({
						judul: "Kode aktivasi PC",
						untuk: `${h.nama} · ${h.jenis} · berlaku 30 menit (sampai ${jam(h.berlaku_sampai)})`,
						nilai: h.kode,
						qr: h.qr,
					});
					muat();
				}
				selesai();
			};
			d.show();
		});
	}

	function aktifkan(b, aktif) {
		const teks = aktif
			? `Aktifkan lagi ${esc(b.company)}? Pemilik dan PC-nya aktif kembali; operator tetap nonaktif sampai pemilik mengaktifkannya.`
			: `Nonaktifkan ${esc(b.company)}? Pemilik, operator dan PC-nya dinonaktifkan dan sesinya diakhiri. Datanya tetap tersimpan.`;
		frappe.confirm(teks, async () => {
			try {
				await panggil("aktifkan", { company: b.company, aktif: aktif ? 1 : 0 });
				galat();
				frappe.show_alert({ message: aktif ? "Bengkel diaktifkan." : "Bengkel dinonaktifkan.", indicator: "green" });
			} catch (e) {
				galat(e);
			}
			muat();
		});
	}

	// The button stays off from the click until the call ends (a double click must not ask twice); a "No" or a
	// closed dialog gives it back
	function cabut(nama, tombol) {
		let jalan = false;
		tombol.disabled = true;
		frappe.confirm(
			`Cabut PC ${esc(nama)}? Sertifikat dan kuncinya langsung ditolak.`,
			async () => {
				jalan = true;
				try {
					await panggil("bpt.perangkat.cabut", { nama });
					galat();
					frappe.show_alert({ message: "PC dicabut.", indicator: "green" });
				} catch (e) {
					galat(e);
					tombol.disabled = false;
				}
				muat();
			},
			() => {
				if (!jalan) tombol.disabled = false;
			}
		);
	}

	page.set_primary_action("Bengkel Baru", () => bengkelBaru(), "add");
	isi.on("click", "button[data-a]", function () {
		// a PC SPBE's buttons belong to no bengkel row
		if (this.dataset.a === "cabut") return cabut(this.dataset.pc, this);
		if (this.dataset.a === "pcspbe") return formPc(null);
		const b = (data.bengkel || [])[+this.dataset.i];
		if (!b) return;
		({
			pemilik: () => formPemilik(b),
			reset: () => resetPemilik(b),
			pc: () => formPc(b),
			nonaktifkan: () => aktifkan(b, false),
			aktifkan: () => aktifkan(b, true),
		})[this.dataset.a]?.();
	});
	isi.on("change", "select.paket", async function () {
		const b = (data.bengkel || [])[+this.dataset.i];
		if (!b) return;
		const paket = this.value;
		this.disabled = true;
		try {
			await panggil("ubah_paket", { company: b.company, paket });
			galat();
			frappe.show_alert({ message: `Paket ${esc(b.company)}: ${esc(paket)}.`, indicator: "green" });
		} catch (e) {
			galat(e);
		}
		muat();
	});
	muat();
	return { muat };
};
