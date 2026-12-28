// The two Pengguna screens, one bundle (`JENIS`): Pengguna Pertamina (Admin Pertamina, on-prem copy,
// bpt/replikasi/akun.py) and Pengguna Bengkel (Pemilik BPT or Pemilik SPBE, cloud, bpt/replikasi/akun_pemilik.py: the owner's
// operators). The server refuses everything else, so this only draws what `daftar` returns and calls the POST
// methods. Errors show inside the screen, never as a dialog; a temporary password shows once in a dialog of its own.
// Since 2026-12-26 a Fiori list (daftar.js: filter bar, sortable columns, pages) with one Kelola button per row: its
// dialog holds the fields and the two sign-in actions, which were three buttons on every row.
import { cocok, saringDaftar, tabelDaftar } from "./daftar.js";

frappe.provide("bpt.pengguna");

const PERAN = ["Pertamina", "Pertamina MOR", "Admin Pertamina"];
const MOR = [1, 2, 3, 4, 5, 6, 7, 8].map((n) => `MOR ${n}`);
const esc = (s) => frappe.utils.escape_html(String(s ?? ""));
const tanggal = (s) => esc(frappe.datetime.str_to_user(String(s).slice(0, 10)));
// a column: {judul, sel(b) -> HTML, nilai(b) what it sorts by}; the first and the last ones are the same on both screens
const NAMA = {
	judul: "Nama",
	sel: (b) => `<span class="fio-utama">${esc(b.nama)}</span><span class="fio-kecil">${esc(b.email)}</span>`,
	nilai: (b) => b.nama || b.email,
};
// coloured by bpt.warna (Abel 2026-12-14): Aktif green, Nonaktif gray, roles by side, OTP Terdaftar green, Belum orange
const STATUS = { judul: "Status", sel: (b) => bpt.warna.pil(b.aktif ? "Aktif" : "Nonaktif"), nilai: (b) => (b.aktif ? 0 : 1) };
const LOGIN = {
	judul: "Login terakhir",
	sel: (b) => esc(b.login_terakhir ? frappe.datetime.str_to_user(b.login_terakhir).replace(/:\d\d$/, "") : "Belum pernah"),
	nilai: (b) => b.login_terakhir,
};
const DIBUAT = { judul: "Dibuat", sel: (b) => (b.dibuat ? tanggal(b.dibuat) : bpt.warna.kosong()), nilai: (b) => b.dibuat };
const PILIH_STATUS = ["status", "Status", [["Aktif", "Aktif"], ["Nonaktif", "Nonaktif"]]];
// the cloud lets this operator in by password alone (Setelan Akses `otp` off, Abel 2026-12-20)
const otp = (b) => (b.otp_wajib === false ? "Tidak wajib" : b.otp ? "Terdaftar" : "Belum");
// "PT SMD (SMD), PT Chunur (CNR)": an operator's sites with their codes
const lokasi = (b, nama_bpt) => (b.bpt ? String(b.bpt).split(", ").map((n) => nama_bpt[n] || n).join(", ") : "");

// what differs between the two screens; everything else is shared
const JENIS = {
	pertamina: {
		metode: "bpt.replikasi.akun.",
		judul: "Akun Pertamina",
		sub: "Akun Pertamina Pusat dan Pertamina MOR yang boleh masuk ke aplikasi ini.",
		tambah: "Tambah Pengguna",
		judul_form: ["Tambah Pengguna", "Kelola Pengguna"],
		kosong: "Belum ada akun.",
		baris: (r) => r || [],
		kolom: () => [
			NAMA,
			{ judul: "Peran", sel: (b) => bpt.warna.pil(b.peran), nilai: (b) => __(b.peran) },
			{ judul: "MOR", sel: (b) => (b.mor ? esc(b.mor) : bpt.warna.kosong()), nilai: (b) => b.mor },
			STATUS, LOGIN, DIBUAT,
		],
		pilih: [["peran", "Peran", PERAN.map((p) => [p, __(p)])], PILIH_STATUS],
		lolos: (b, f) => !f.peran || b.peran === f.peran,
		field: (b) => [
			{ fieldname: "peran", label: "Peran", fieldtype: "Select", options: PERAN.join("\n"), reqd: 1, default: b?.peran || "Pertamina" },
			{ fieldname: "mor", label: "MOR (Marketing Operation Region)", description: "Wilayah Pertamina: akun ini hanya melihat BPT di wilayah ini.", fieldtype: "Select", options: ["", ...MOR].join("\n"), default: b?.mor, depends_on: "eval:doc.peran=='Pertamina MOR'", mandatory_depends_on: "eval:doc.peran=='Pertamina MOR'" },
		],
		simpan: (v) => ({ email: v.email, nama: v.nama, peran: v.peran, mor: v.peran === "Pertamina MOR" ? v.mor : null, aktif: v.aktif ? 1 : 0 }),
		reset_sandi: false, // Admin Pertamina's reset_2fa returns nothing: the QR shows at the next sign-in
	},
	bengkel: {
		metode: "bpt.replikasi.akun_pemilik.",
		judul: "Akun Operator",
		sub: "Operator BPT dan SPBE milik perusahaan Anda.",
		tambah: "Tambah Operator",
		judul_form: ["Tambah Operator", "Kelola Operator"],
		kosong: "Belum ada operator.",
		baris: (r) => r?.pengguna || [],
		kolom: (nama_bpt) => [
			NAMA,
			{ judul: "Lokasi", sel: (b) => (b.bpt ? esc(lokasi(b, nama_bpt())) : bpt.warna.kosong()), nilai: (b) => lokasi(b, nama_bpt()) },
			STATUS,
			{ judul: "OTP", sel: (b) => bpt.warna.pil(otp(b)), nilai: otp },
			LOGIN, DIBUAT,
		],
		pilih: [["lokasi", "Lokasi", []], PILIH_STATUS],
		lolos: (b, f) => !f.lokasi || String(b.bpt || "").split(", ").includes(f.lokasi),
		field: (b, daftar) => {
			// Frappe's Select writes labels with .html(): escape them (the server fences bpt_kode too, utils.TEKS_FIELD)
			// an owner of a BPT and an SPBE picks either (Abel 2026-12-07): the kind is in the label, the server gives the role
			const pilihan = (daftar?.bpt || []).map((x) => ({ value: x.nama, label: esc(`${x.jenis || "BPT"} · ${x.kode ? `${x.nama} (${x.kode})` : x.nama}`) }));
			const satu = pilihan.length === 1 ? pilihan[0].value : undefined;
			return [{ fieldname: "plant_floor", label: "Lokasi", fieldtype: "Select", options: pilihan, reqd: 1, default: b?.bpt || satu, hidden: satu && (!b?.bpt || b.bpt === satu) ? 1 : 0 }];
		},
		simpan: (v) => ({ email: v.email, nama: v.nama, plant_floor: v.plant_floor, aktif: v.aktif ? 1 : 0 }),
		// on the cloud /login shows the QR only with a fresh temporary password, so reset_2fa hands one out
		reset_sandi: true,
	},
};
// the sign-in actions at the foot of an account's dialog, each with what it is for
const MASUK = `<div class="bpt-masuk"><h4>Tidak bisa masuk?</h4>
	<div><span>Lupa kata sandi</span><button type="button" class="fio-tombol kecil" data-a="sandi">Sandi sementara</button></div>
	<div><span>HP hilang atau ganti HP</span><button type="button" class="fio-tombol kecil" data-a="2fa">Reset OTP</button></div></div>`;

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
	const isi = $(`<div class="bpt-pengguna fio-halaman">
		<div class="fio-kepala"><div><h2 class="fio-judul">${esc(J.judul)}</h2><div class="fio-subjudul">${esc(J.sub)}</div></div>
			<div class="fio-aksi"><button type="button" class="fio-tombol utama tambah">${esc(J.tambah)}</button></div></div>
		<div class="fio-galat galat"></div>
		<div class="fio-kartu"><div class="fio-toolbar"><h3 class="fio-toolbar-judul"></h3></div><div class="tabel"></div></div></div>`).appendTo(page.main);
	const galat = (e) => isi.find(".galat").text(e ? e.message : "");
	let baris = [];
	let daftar = null;
	// site name -> "name (code)", from the last `daftar`
	const namaBpt = () => Object.fromEntries((daftar?.bpt || []).map((x) => [x.nama, x.kode ? `${x.nama} (${x.kode})` : x.nama]));
	const saring = saringDaftar({ petunjuk: "Nama atau email", pilih: J.pilih }, () => gambar(true));
	saring.el.insertAfter(isi.find(".galat"));
	const kolom = [...J.kolom(namaBpt), { judul: "", sel: (b) => `<button type="button" class="fio-tombol kecil" data-email="${esc(b.email)}">Kelola</button>` }];
	const tabel = tabelDaftar(isi.find(".tabel"), {
		kolom, urut: kolom.indexOf(DIBUAT), turun: true, // the newest account first (Abel 2026-12-22)
		atribut: (b) => (b.aktif ? "" : 'class="mati"'),
	});

	async function muat() {
		tabel.lupa();
		isi.find(".tabel").html('<div class="pesan bpt-memuat fio-kosong">Memuat…</div>');
		try {
			daftar = await kirim("daftar", {}, "GET");
			baris = J.baris(daftar);
		} catch (e) {
			isi.find(".tabel").html("");
			return galat(e);
		}
		galat();
		saring.el.find('[data-saring="lokasi"]').closest("label").toggle((daftar?.bpt || []).length > 1); // one site: nothing to choose
		saring.opsi("lokasi", (daftar?.bpt || []).map((x) => [x.nama, namaBpt()[x.nama]]));
		gambar();
	}

	function gambar(keAwal) {
		if (!daftar) return; // typed in the filter while the rows are still on their way
		const f = saring.nilai();
		const kena = baris.filter(
			(b) => cocok(f.cari, [b.nama, b.email]) && (!f.status || (f.status === "Aktif") === !!b.aktif) && J.lolos(b, f)
		);
		isi.find(".fio-toolbar-judul").text(kena.length === baris.length ? `Akun (${baris.length})` : `Akun (${kena.length} dari ${baris.length})`);
		tabel.isi(kena, baris.length ? "Tidak ada akun yang cocok." : J.kosong, keAwal);
	}

	function form(b) {
		const baru = !b;
		const d = new frappe.ui.Dialog({
			title: J.judul_form[baru ? 0 : 1],
			fields: [
				{ fieldname: "email", label: "Email", fieldtype: "Data", options: "Email", reqd: 1, read_only: baru ? 0 : 1, default: b?.email },
				{ fieldname: "nama", label: "Nama", fieldtype: "Data", reqd: 1, default: b?.nama },
				...J.field(b, daftar),
				{ fieldname: "aktif", label: "Aktif", fieldtype: "Check", default: b ? b.aktif : 1 },
				...(baru ? [] : [{ fieldname: "masuk", fieldtype: "HTML", options: MASUK }]),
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
		d.$wrapper.on("click", "[data-a]", function () {
			d.hide();
			(this.dataset.a === "sandi" ? sandi : dua)(b);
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
		// every close (the button, the X, Esc, a click outside) takes the password out of the DOM and out of
		// request.js's memory of the last answer
		d.onhide = () => {
			frappe.last_response = null;
			frappe.last_request = null;
			d.$wrapper.remove();
		};
		d.show();
	}

	function dua(b) {
		const lanjut = J.reset_sandi ? " Sandi lamanya juga tidak berlaku lagi: berikan sandi sementara yang muncul sesudah ini." : "";
		frappe.confirm(`Reset OTP ${esc(b.nama)}? Saat masuk berikutnya, kode QR baru muncul di layar login.${lanjut}`, async () => {
			try {
				const pw = await kirim("reset_2fa", { email: b.email });
				galat();
				if (J.reset_sandi && pw) tampil_sandi(b.email, pw);
				else frappe.show_alert({ message: "OTP direset.", indicator: "green" });
			} catch (e) {
				galat(e);
			}
		});
	}

	isi.on("click", ".tambah", () => form());
	isi.on("click", "[data-email]", function () {
		form(baris.find((b) => b.email === this.dataset.email));
	});
	muat();
	return { muat };
};
