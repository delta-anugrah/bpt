// Bengkel (page `bengkel`, cloud only, System Manager; bpt/bengkel.py, Abel 2026-11-06): our team registers a
// bengkel (a BPT company) and later its owner and machines, from Desk instead of the server's terminal. The server
// judges everything; this draws what `daftar` returns and calls the POST methods.
// - No error dialog: every call is silent; a `Salah` names its field in the response key `bpt_salah` and its text
//   goes under that field, anything else into the dialog's or the screen's own error line.
// - A secret (a temporary password, a machine's `key:secret`) shows once, in a dialog that closes only by its own
//   button, and is dropped (variable and DOM) when it closes. Typed passwords travel as `pwd_sementara` and are
//   never logged.
// - Every name is escaped (`esc`) or written with .text()/.val().
frappe.provide("bpt.bengkel");

const M = "bpt.bengkel.";
const KUNCI_SALAH = "bpt_salah"; // bengkel.KUNCI_SALAH
const KOP_RAHASIA = "SIMPAN SEKARANG, tidak ditampilkan lagi"; // pasang.KOP_RAHASIA
const LAIN = "__lain__"; // the pick's "PT lain (ketik)"
const PAKET = ["Pro", "Max"];
const MOR = [1, 2, 3, 4, 5, 6, 7, 8].map((n) => ({ value: String(n), label: `MOR ${n}` }));
const SANDI = ["Acak", "Ketik sendiri"];
const esc = (s) => frappe.utils.escape_html(String(s ?? ""));
const slug = (s) => String(s ?? "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || "mesin";
const waktu = (s) => (s ? frappe.datetime.str_to_user(s) : "belum pernah");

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
.bpt-bengkel .lencana{display:inline-block;margin-left:6px;padding:0 6px;border-radius:var(--border-radius-full, 999px);background:var(--red-100, #fee2e2);color:var(--red-700, #b91c1c);font-size:var(--text-xs);font-weight:500}
.bpt-bengkel .pesan{color:var(--text-muted);padding:40px 0;text-align:center}
.bpt-bengkel select.paket{width:auto;min-width:72px}
.bpt-bengkel-dialog .bpt-salah{color:var(--red-600);font-size:var(--text-sm);margin-top:4px}
.bpt-bengkel-dialog input[data-fieldname=singkatan],.bpt-bengkel-dialog input[data-fieldname=kode]{text-transform:uppercase}
.bpt-rahasia .kop{font-weight:600;color:var(--red-600);margin-bottom:8px}
.bpt-rahasia input{font-family:var(--font-stack-monospace, monospace)}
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
			method: M + metode,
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
function tampilRahasia({ judul, untuk, nilai, berkas }) {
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
		isi.find("input").val(rahasia).on("focus", function () {
			this.select();
		});
		d.fields_dict.isi.$wrapper.append(isi);
		d.add_custom_action("Salin", () => {
			frappe.utils.copy_to_clipboard(rahasia);
		});
		if (berkas) {
			d.add_custom_action("Unduh", () => {
				const url = URL.createObjectURL(new Blob([`${rahasia}\n`], { type: "text/plain" }));
				const a = document.createElement("a");
				a.href = url;
				a.download = berkas;
				document.body.appendChild(a);
				a.click();
				a.remove();
				setTimeout(() => URL.revokeObjectURL(url), 1000);
			});
		}
		const tutup = d.hide.bind(d);
		d.hide = () => boleh && tutup();
		d.onhide = () => {
			rahasia = nilai = null;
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
		isi.find(".peringatan").prop("hidden", !!data.mesin_aktif).text("Endpoint mesin belum aktif di server ini.");
		const baris = data.bengkel || [];
		if (!baris.length) return isi.find(".tabel").html('<div class="pesan">Belum ada bengkel.</div>');
		const tr = baris.map((b, i) => barisHtml(b, i)).join("");
		isi.find(".tabel").html(
			`<table><thead><tr><th>PT</th><th>Singkatan</th><th>MOR</th><th>Paket</th><th>Pemilik</th><th>Operator</th><th>Mesin</th><th></th></tr></thead><tbody>${tr}</tbody></table>`
		);
	}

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
		const mesin = (b.mesin || []).length
			? b.mesin
					.map((m) => `<div>${esc(m.nama || m.email)} <span class="text-muted small">${esc(waktu(m.terakhir))}</span></div>`)
					.join("")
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
					tombol("mesin", "Tambah Mesin"),
					(b.mesin || []).length ? tombol("kunci", "Ganti kunci") : "",
					tombol("nonaktifkan", "Nonaktifkan"),
			  ].join("");
		return `<tr class="${b.nonaktif ? "mati" : ""}">
			<td>${esc(b.company)}${b.nonaktif ? '<span class="lencana">Nonaktif</span>' : ""}<div class="text-muted small">${esc(b.kode)}${
			b.kota ? " · " + esc(b.kota) : ""
		}</div></td>
			<td>${esc(b.singkatan)}</td><td>${b.mor ? "MOR " + esc(b.mor) : ""}</td><td>${paket}</td>
			<td>${pemilik}</td><td>${esc(b.operator ?? 0)}</td><td>${mesin}</td><td class="aksi">${aksi}</td></tr>`;
	}

	// ---------- Bengkel Baru, then Pemilik, then Mesin ----------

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
						await formMesin(b, true);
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

	function formMesin(b, lewati = false) {
		return new Promise((selesai) => {
			let hasil = null;
			const d = dialog({
				title: `Mesin: ${esc(b.company)}`,
				fields: [{ fieldname: "nama", label: "Nama mesin", fieldtype: "Data", reqd: 1, description: "Misal Timbang 1. Satu nama satu mesin di BPT ini." }],
				primary_action_label: "Buat",
				primary_action: (v) =>
					d
						.kirim(() => panggil("buat_mesin", { plant_floor: b.plant_floor, nama: v.nama }))
						.then((h) => {
							hasil = { ...h, nama: v.nama };
							d.hide();
						})
						.catch(() => {}),
				secondary_action_label: lewati ? "Lewati" : "Batal",
				secondary_action: () => d.hide(),
			});
			d.onhide = async () => {
				d.$wrapper.remove();
				if (hasil) {
					await rahasiaMesin(b, hasil);
					hasil = null;
					muat();
				}
				selesai();
			};
			d.show();
		});
	}

	function rahasiaMesin(b, h) {
		return tampilRahasia({
			judul: "Kunci Mesin",
			untuk: `Kunci untuk ${h.email}. Pasang di mesin sebagai key:secret.`,
			nilai: h.kunci,
			berkas: `mesin-${slug(b.kode)}-${slug(h.nama)}.txt`,
		});
	}

	function gantiKunci(b) {
		const mesin = b.mesin || [];
		const jalan = async (m) => {
			try {
				const h = await panggil("ganti_kunci", { email: m.email });
				galat();
				await rahasiaMesin(b, { ...h, nama: m.nama || m.email.split("@")[0] });
				muat();
			} catch (e) {
				galat(e);
			}
		};
		const tanya = (m) =>
			frappe.confirm(`Ganti kunci mesin ${esc(m.nama || m.email)}? Kunci lama langsung tidak berlaku.`, () => jalan(m));
		if (mesin.length === 1) return tanya(mesin[0]);
		const d = new frappe.ui.Dialog({
			title: `Ganti kunci: ${esc(b.company)}`,
			fields: [
				{
					fieldname: "email",
					label: "Mesin",
					fieldtype: "Select",
					reqd: 1,
					options: mesin.map((m) => ({ value: m.email, label: esc(m.nama || m.email) })),
					default: mesin[0]?.email,
				},
			],
			primary_action_label: "Lanjut",
			primary_action: (v) => {
				d.hide();
				tanya(mesin.find((m) => m.email === v.email));
			},
		});
		d.show();
	}

	function aktifkan(b, aktif) {
		const teks = aktif
			? `Aktifkan lagi ${esc(b.company)}? Pemilik dan mesinnya aktif kembali; operator tetap nonaktif sampai pemilik mengaktifkannya.`
			: `Nonaktifkan ${esc(b.company)}? Pemilik, operator dan mesinnya dinonaktifkan dan sesinya diakhiri. Datanya tetap tersimpan.`;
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

	page.set_primary_action("Bengkel Baru", () => bengkelBaru(), "add");
	isi.on("click", "button[data-a]", function () {
		const b = (data.bengkel || [])[+this.dataset.i];
		if (!b) return;
		({
			pemilik: () => formPemilik(b),
			reset: () => resetPemilik(b),
			mesin: () => formMesin(b),
			kunci: () => gantiKunci(b),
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
