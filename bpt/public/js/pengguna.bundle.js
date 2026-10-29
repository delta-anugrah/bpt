// Pengguna Pertamina (Admin Pertamina, on-prem copy): the accounts bpt/replikasi/akun.py lets an admin manage. The server
// refuses everything else, so this only draws what `daftar` returns and calls the four POST methods. Errors show inside the
// screen, never as a dialog; the temporary password shows once in a dialog of its own.
frappe.provide("bpt.pengguna");

const AKUN = "bpt.replikasi.akun.";
const PERAN = ["Pertamina", "Pertamina MOR", "Admin Pertamina"];
const MOR = [1, 2, 3, 4, 5, 6, 7, 8].map((n) => `MOR ${n}`);
const CSS = `
.bpt-pengguna{padding:0 15px 24px}
.bpt-pengguna .galat{color:var(--red-600);margin:8px 0;min-height:1.2em}
.bpt-pengguna table{width:100%;background:var(--card-bg);border:1px solid var(--border-color);border-radius:var(--border-radius-lg)}
.bpt-pengguna th,.bpt-pengguna td{padding:8px 12px;border-bottom:1px solid var(--border-color);vertical-align:middle}
.bpt-pengguna th{color:var(--text-muted);font-weight:500;font-size:var(--text-sm)}
.bpt-pengguna td.aksi{white-space:nowrap;text-align:right}
.bpt-pengguna .mati{opacity:.55}
.bpt-pengguna .pesan{color:var(--text-muted);padding:40px 0;text-align:center}
@media (max-width:767px){.bpt-pengguna{overflow-x:auto}}`;
const esc = (s) => frappe.utils.escape_html(String(s ?? ""));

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

function panggil(metode, args, tipe = "POST") {
	return new Promise((selesai, gagal) =>
		frappe.call({
			method: AKUN + metode,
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

bpt.pengguna.pasang = function (page) {
	if (!document.getElementById("bpt-pengguna-css")) $(`<style id="bpt-pengguna-css">${CSS}</style>`).appendTo(document.head);
	const isi = $('<div class="bpt-pengguna"><div class="galat"></div><div class="tabel"></div></div>').appendTo(page.main);
	const galat = (e) => isi.find(".galat").text(e ? e.message : "");
	let baris = [];

	async function muat() {
		isi.find(".tabel").html('<div class="pesan">Memuat…</div>');
		try {
			baris = (await panggil("daftar", {}, "GET")) || [];
		} catch (e) {
			isi.find(".tabel").html("");
			return galat(e);
		}
		galat();
		if (!baris.length) return isi.find(".tabel").html('<div class="pesan">Belum ada akun.</div>');
		const tr = baris
			.map(
				(b, i) => `<tr class="${b.aktif ? "" : "mati"}"><td>${esc(b.nama)}<div class="text-muted small">${esc(b.email)}</div></td>
				<td>${esc(b.peran)}</td><td>${esc(b.mor)}</td><td>${b.aktif ? "Aktif" : "Nonaktif"}</td>
				<td>${esc(b.login_terakhir ? frappe.datetime.str_to_user(b.login_terakhir) : "Belum pernah")}</td>
				<td class="aksi"><button class="btn btn-xs btn-default" data-a="ubah" data-i="${i}">Ubah</button>
				<button class="btn btn-xs btn-default" data-a="sandi" data-i="${i}">Sandi sementara</button>
				<button class="btn btn-xs btn-default" data-a="2fa" data-i="${i}">Reset 2FA</button></td></tr>`
			)
			.join("");
		isi.find(".tabel").html(
			`<table><thead><tr><th>Nama</th><th>Peran</th><th>MOR</th><th>Status</th><th>Login terakhir</th><th></th></tr></thead><tbody>${tr}</tbody></table>`
		);
	}

	function form(b) {
		const baru = !b;
		const d = new frappe.ui.Dialog({
			title: baru ? "Tambah Pengguna" : "Ubah Pengguna",
			fields: [
				{ fieldname: "email", label: "Surel / Email", fieldtype: "Data", options: "Email", reqd: 1, read_only: baru ? 0 : 1, default: b?.email },
				{ fieldname: "nama", label: "Nama", fieldtype: "Data", reqd: 1, default: b?.nama },
				{ fieldname: "peran", label: "Peran", fieldtype: "Select", options: PERAN.join("\n"), reqd: 1, default: b?.peran || "Pertamina" },
				{ fieldname: "mor", label: "MOR (Marketing Operation Region)", description: "Wilayah Pertamina: akun ini hanya melihat BPT di wilayah ini.", fieldtype: "Select", options: ["", ...MOR].join("\n"), default: b?.mor, depends_on: "eval:doc.peran=='Pertamina MOR'", mandatory_depends_on: "eval:doc.peran=='Pertamina MOR'" },
				{ fieldname: "aktif", label: "Aktif", fieldtype: "Check", default: b ? b.aktif : 1 },
				{ fieldname: "pesan", fieldtype: "HTML", options: '<div class="text-danger galat-form"></div>' },
			],
			primary_action_label: "Simpan",
			primary_action: async (v) => {
				d.get_primary_btn().prop("disabled", true);
				try {
					await panggil("simpan_user", { email: v.email, nama: v.nama, peran: v.peran, mor: v.peran === "Pertamina MOR" ? v.mor : null, aktif: v.aktif ? 1 : 0 });
					d.hide();
					galat();
					muat();
					if (baru && v.aktif) {
						// a new account has no password: hand out its temporary one right away (Abel 2026-10-29)
						try {
							tampil_sandi(v.email, await panggil("sandi_sementara", { email: v.email }));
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
				tampil_sandi(b.email, await panggil("sandi_sementara", { email: b.email }));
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
		d.show();
	}

	function dua(b) {
		frappe.confirm(`Reset 2FA ${esc(b.nama)}? Saat masuk berikutnya, kode QR baru muncul di layar login.`, async () => {
			try {
				await panggil("reset_2fa", { email: b.email });
				galat();
				frappe.show_alert({ message: "2FA direset.", indicator: "green" });
			} catch (e) {
				galat(e);
			}
		});
	}

	page.set_primary_action("Tambah Pengguna", () => form(), "add");
	isi.on("click", "button[data-a]", function () {
		const b = baris[+this.dataset.i];
		({ ubah: form, sandi, "2fa": dua })[this.dataset.a](b);
	});
	muat();
	return { muat };
};
