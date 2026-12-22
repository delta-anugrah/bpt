// The two Pengguna screens, one bundle (`JENIS`): Pengguna Pertamina (Admin Pertamina, on-prem copy,
// bpt/replikasi/akun.py) and Pengguna Bengkel (Pemilik BPT or Pemilik SPBE, cloud, bpt/replikasi/akun_pemilik.py: the owner's
// operators). The server refuses everything else, so this only draws what `daftar` returns and calls the POST
// methods. Errors show inside the screen, never as a dialog; a temporary password shows once in a dialog of its own.
import { URUT, urutkan } from "./urut.js";

frappe.provide("bpt.pengguna");

const PERAN = ["Pertamina", "Pertamina MOR", "Admin Pertamina"];
const MOR = [1, 2, 3, 4, 5, 6, 7, 8].map((n) => `MOR ${n}`);
const esc = (s) => frappe.utils.escape_html(String(s ?? ""));
const login = (b) => esc(b.login_terakhir ? frappe.datetime.str_to_user(b.login_terakhir) : "Belum pernah");
// coloured by bpt.warna (Abel 2026-12-14): Aktif green, Nonaktif gray, roles by side, OTP Terdaftar green, Belum orange
const aktif = (b) => bpt.warna.pil(b.aktif ? "Aktif" : "Nonaktif");

// what differs between the two screens; everything else is shared
const JENIS = {
	pertamina: {
		metode: "bpt.replikasi.akun.",
		tambah: "Tambah Pengguna",
		judul_form: ["Tambah Pengguna", "Ubah Pengguna"],
		kosong: "Belum ada akun.",
		baris: (r) => r || [],
		kolom: ["Nama", "Peran", "MOR", "Status", "Login terakhir"],
		sel: (b) => [`${esc(b.nama)}<div class="text-muted small">${esc(b.email)}</div>`, bpt.warna.pil(b.peran), b.mor ? esc(b.mor) : bpt.warna.kosong(), aktif(b), login(b)],
		field: (b) => [
			{ fieldname: "peran", label: "Peran", fieldtype: "Select", options: PERAN.join("\n"), reqd: 1, default: b?.peran || "Pertamina" },
			{ fieldname: "mor", label: "MOR (Marketing Operation Region)", description: "Wilayah Pertamina: akun ini hanya melihat BPT di wilayah ini.", fieldtype: "Select", options: ["", ...MOR].join("\n"), default: b?.mor, depends_on: "eval:doc.peran=='Pertamina MOR'", mandatory_depends_on: "eval:doc.peran=='Pertamina MOR'" },
		],
		simpan: (v) => ({ email: v.email, nama: v.nama, peran: v.peran, mor: v.peran === "Pertamina MOR" ? v.mor : null, aktif: v.aktif ? 1 : 0 }),
		reset_sandi: false, // Admin Pertamina's reset_2fa returns nothing: the QR shows at the next sign-in
	},
	bengkel: {
		metode: "bpt.replikasi.akun_pemilik.",
		tambah: "Tambah Operator",
		judul_form: ["Tambah Operator", "Ubah Operator"],
		kosong: "Belum ada operator.",
		baris: (r) => r?.pengguna || [],
		kolom: ["Nama", "Lokasi", "Status", "OTP", "Login terakhir"],
		sel: (b, nama_bpt) => [
			`${esc(b.nama)}<div class="text-muted small">${esc(b.email)}</div>`,
			b.bpt ? esc(String(b.bpt).split(", ").map((n) => nama_bpt[n] || n).join(", ")) : bpt.warna.kosong(),
			aktif(b),
			// the cloud lets this operator in by password alone (Setelan Akses `otp` off, Abel 2026-12-20)
			bpt.warna.pil(b.otp_wajib === false ? "Tidak wajib" : b.otp ? "Terdaftar" : "Belum"),
			login(b),
		],
		field: (b, daftar) => {
			// Frappe's Select writes labels with .html(): escape them (the server fences bpt_kode too, utils.TEKS_FIELD)
			// an owner of a BPT and an SPBE picks either (Abel 2026-12-07): the kind is in the label, the server gives the role
			const pilihan = (daftar?.bpt || []).map((x) => ({ value: x.nama, label: esc(`${x.jenis || "BPT"} · ${x.kode ? `${x.nama} (${x.kode})` : x.nama}`) }));
			const satu = pilihan.length === 1 ? pilihan[0].value : undefined;
			return [{ fieldname: "plant_floor", label: "Lokasi", fieldtype: "Select", options: pilihan, reqd: 1, default: b?.bpt || satu }];
		},
		simpan: (v) => ({ email: v.email, nama: v.nama, plant_floor: v.plant_floor, aktif: v.aktif ? 1 : 0 }),
		// on the cloud /login shows the QR only with a fresh temporary password, so reset_2fa hands one out
		reset_sandi: true,
	},
};
const CSS = `
.bpt-pengguna{padding:0 15px 24px}
.bpt-pengguna .galat{color:var(--red-600);margin:8px 0;min-height:1.2em}
.bpt-pengguna .alat{display:flex;gap:8px;align-items:center;margin:8px 0;color:var(--text-muted);font-size:var(--text-sm)}
.bpt-pengguna .alat select{width:auto}
.bpt-pengguna table{width:100%;background:var(--card-bg);border:1px solid var(--border-color);border-radius:var(--border-radius-lg)}
.bpt-pengguna th,.bpt-pengguna td{padding:8px 12px;border-bottom:1px solid var(--border-color);vertical-align:middle}
.bpt-pengguna th{color:var(--text-muted);font-weight:500;font-size:var(--text-sm)}
.bpt-pengguna td.aksi{white-space:nowrap;text-align:right}
.bpt-pengguna .mati{opacity:.55}
.bpt-pengguna .pesan{color:var(--text-muted);padding:40px 0;text-align:center}
@media (max-width:767px){.bpt-pengguna{overflow-x:auto}}`;

// Frappe's error callback gets the parsed body of a 417, an xhr for some other statuses and nothing for a 403: read the
// server's message from whichever it is
function teksGalat(r, bawaan) {
	try {
		let o = r;
		if (typeof o === "string") o = JSON.parse(o);
		let pesan = o?._server_messages || o?.responseJSON?._server_messages;
		if (!pesan && o?.responseText) pesan = JSON.parse(o.responseText)._server_messages;
		const m = JSON.parse(pesan || "[]")[0];
		const t = m && frappe.utils.html2text(JSON.parse(m).message);
		if (t) return t;
	} catch (e) {}
	return bawaan;
}
bpt.pengguna.teksGalat = teksGalat;

function panggil(awalan, metode, args, tipe = "POST") {
	return new Promise((selesai, gagal) =>
		frappe.call({
			method: awalan + metode,
			type: tipe,
			args,
			silent: true, // the screen says what went wrong itself
			callback: (r) => selesai(r.message),
			// a 403 (the server's "Tidak diizinkan.") reaches `error` with nothing; this runs first with the parsed body
			error_handlers: { PermissionError: (r) => gagal(new Error(teksGalat(r, "Tidak diizinkan."))) },
			error: (r) => gagal(new Error(teksGalat(r, "Tidak berhasil. Coba lagi."))),
		})
	);
}

bpt.pengguna.pasang = function (page, jenis = "pertamina") {
	const J = JENIS[jenis] || JENIS.pertamina;
	const kirim = (metode, args, tipe) => panggil(J.metode, metode, args, tipe);
	if (!document.getElementById("bpt-pengguna-css")) $(`<style id="bpt-pengguna-css">${CSS}</style>`).appendTo(document.head);
	const isi = $(`<div class="bpt-pengguna"><div class="galat"></div>
		<label class="alat">Urutkan:<select class="form-control input-sm urut">${URUT.map(([v, t]) => `<option value="${v}">${t}</option>`).join("")}</select></label>
		<div class="tabel"></div></div>`).appendTo(page.main);
	const galat = (e) => isi.find(".galat").text(e ? e.message : "");
	let baris = [];
	let daftar = null;

	async function muat() {
		isi.find(".tabel").html('<div class="pesan bpt-memuat">Memuat…</div>');
		try {
			daftar = await kirim("daftar", {}, "GET");
			baris = J.baris(daftar);
		} catch (e) {
			isi.find(".tabel").html("");
			return galat(e);
		}
		galat();
		gambar();
	}

	// the rows in Urutkan's order (newest first by default); `data-i` indexes this sorted `baris`
	function gambar() {
		baris = urutkan(baris, isi.find("select.urut").val(), (b) => b.dibuat, (b) => b.nama || b.email);
		if (!baris.length) return isi.find(".tabel").html(`<div class="pesan">${esc(J.kosong)}</div>`);
		const kode = Object.fromEntries((daftar?.bpt || []).map((x) => [x.nama, x.kode ? `${x.nama} (${x.kode})` : x.nama]));
		const tr = baris
			.map(
				(b, i) => `<tr class="${b.aktif ? "" : "mati"}">${J.sel(b, kode).map((s) => `<td>${s}</td>`).join("")}
				<td class="aksi"><button class="btn btn-xs btn-default" data-a="ubah" data-i="${i}">Ubah</button>
				<button class="btn btn-xs btn-default" data-a="sandi" data-i="${i}">Sandi sementara</button>
				<button class="btn btn-xs btn-default" data-a="2fa" data-i="${i}">Reset 2FA</button></td></tr>`
			)
			.join("");
		isi.find(".tabel").html(
			`<table><thead><tr>${J.kolom.map((k) => `<th>${esc(k)}</th>`).join("")}<th></th></tr></thead><tbody>${tr}</tbody></table>`
		);
	}

	function form(b) {
		const baru = !b;
		const d = new frappe.ui.Dialog({
			title: J.judul_form[baru ? 0 : 1],
			fields: [
				{ fieldname: "email", label: "Surel / Email", fieldtype: "Data", options: "Email", reqd: 1, read_only: baru ? 0 : 1, default: b?.email },
				{ fieldname: "nama", label: "Nama", fieldtype: "Data", reqd: 1, default: b?.nama },
				...J.field(b, daftar),
				{ fieldname: "aktif", label: "Aktif", fieldtype: "Check", default: b ? b.aktif : 1 },
				{ fieldname: "pesan", fieldtype: "HTML", options: '<div class="text-danger galat-form"></div>' },
			],
			primary_action_label: "Simpan",
			primary_action: async (v) => {
				d.get_primary_btn().prop("disabled", true);
				try {
					await kirim("simpan_user", J.simpan(v));
					d.hide();
					galat();
					muat();
					if (baru && v.aktif) {
						// a new account has no password: hand out its temporary one right away (Abel 2026-10-29)
						try {
							tampil_sandi(v.email, await kirim("sandi_sementara", { email: v.email }));
						} catch (e) {
							frappe.show_alert({ message: "Akun dibuat. Beri sandi sementara supaya bisa masuk.", indicator: "orange" });
						}
					} else if (baru) {
						frappe.show_alert({ message: "Akun dibuat (nonaktif). Beri sandi sementara setelah diaktifkan.", indicator: "green" });
					}
				} catch (e) {
					d.$wrapper.find(".galat-form").text(e.message);
					d.get_primary_btn().prop("disabled", false);
				}
			},
		});
		d.show();
	}

	function sandi(b) {
		frappe.confirm(`Buat sandi sementara untuk ${esc(b.nama)}? Sandi lama tidak berlaku lagi dan sesinya diakhiri.`, async () => {
			try {
				tampil_sandi(b.email, await kirim("sandi_sementara", { email: b.email }));
			} catch (e) {
				galat(e);
			}
		});
	}

	function tampil_sandi(email, pw) {
		const d = new frappe.ui.Dialog({
			title: "Sandi Sementara",
			fields: [
				{ fieldtype: "HTML", options: `<p>Sandi untuk <b>${esc(email)}</b>. Sandi ini hanya tampil sekali, berlaku 24 jam, dan wajib diganti saat masuk pertama.</p>
					<p><code style="font-size:1.3em;user-select:all">${esc(pw)}</code></p>` },
			],
			primary_action_label: "Salin dan tutup",
			primary_action: () => {
				frappe.utils.copy_to_clipboard(pw);
				d.hide();
			},
		});
		// every close (the button, the X, Esc, a click outside) takes the password out of the DOM
		d.onhide = () => d.$wrapper.remove();
		d.show();
	}

	function dua(b) {
		const lanjut = J.reset_sandi ? " Sandi lamanya juga tidak berlaku lagi: berikan sandi sementara yang muncul sesudah ini." : "";
		frappe.confirm(`Reset 2FA ${esc(b.nama)}? Saat masuk berikutnya, kode QR baru muncul di layar login.${lanjut}`, async () => {
			try {
				const pw = await kirim("reset_2fa", { email: b.email });
				galat();
				if (J.reset_sandi && pw) tampil_sandi(b.email, pw);
				else frappe.show_alert({ message: "2FA direset.", indicator: "green" });
			} catch (e) {
				galat(e);
			}
		});
	}

	isi.on("change", "select.urut", () => gambar());
	page.set_primary_action(J.tambah, () => form(), "add");
	isi.on("click", "button[data-a]", function () {
		const b = baris[+this.dataset.i];
		({ ubah: form, sandi, "2fa": dua })[this.dataset.a](b);
	});
	muat();
	return { muat };
};
