// Kunci API (System Manager, modes tunggal/sumber; bpt/kunci_api.py, Abel 2026-11-19). Write-only: the server sends
// set/empty and the last 4 characters, never a key. Every value goes in through textContent; a refusal is a line in
// the dialog or an alert, never an error dialog (Jesse 2026-10-21).
const KA = "bpt.kunci_api.";

function galatDari(r, bawaan) {
	try {
		let o = typeof r === "string" ? JSON.parse(r) : r;
		if (o?.responseText && !o._server_messages) o = JSON.parse(o.responseText);
		const m = JSON.parse(o?._server_messages || "[]")[0];
		const t = m && frappe.utils.html2text(JSON.parse(m).message);
		if (t) return t;
	} catch (x) {}
	return bawaan;
}

function panggil(metode, args, tipe) {
	return new Promise((selesai, gagal) =>
		frappe.call({
			method: KA + metode,
			type: tipe,
			args,
			silent: true,
			callback: (r) => selesai(r.message),
			error_handlers: { PermissionError: (r) => gagal(galatDari(r, "Tidak diizinkan.")) },
			error: (r) => gagal(galatDari(r, "Tidak berhasil. Coba lagi.")),
		})
	);
}

function lupakan() {
	// request.js keeps the last request's form (the typed key and password) in frappe.last_request
	frappe.last_request = null;
	frappe.last_response = null;
}

// the voices `suara.py` knows by name (a voice id is no secret: shown by name, picked from a list)
const SUARA = [
	{ id: "", nama: "Charlie", ket: "bawaan, gratis" },
	{ id: "1k39YpzqXZn52BgyLyGO", nama: "Bian", ket: "bahasa Indonesia, paket ElevenLabs berbayar" },
];
const LAIN = "ID lain";
const namaSuara = (akhir) => SUARA.find((v) => v.id && v.id.slice(-4) === akhir)?.nama;

const CSS = `
.bpt-kunci{padding:var(--padding-md) 15px 24px}
.bpt-kunci .kop{color:var(--text-muted);margin:0 0 var(--margin-lg)}
.bpt-kunci h4{font-size:var(--text-md);font-weight:600;margin:var(--margin-lg) 0 var(--margin-sm)}
.bpt-kunci .kartu{display:flex;gap:16px;align-items:center;border:1px solid var(--border-color);border-radius:var(--border-radius-md);
 padding:14px 16px;margin-bottom:8px;background:var(--card-bg)}
.bpt-kunci .isi{flex:1;min-width:0}
.bpt-kunci .judul{font-weight:600;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.bpt-kunci .ket{color:var(--text-muted);font-size:var(--text-sm);margin-top:4px}
.bpt-kunci .aksi{display:flex;flex-direction:column;align-items:flex-end;gap:6px;white-space:nowrap}
.bpt-kunci .btn-default{border:1px solid var(--gray-300,#d1d5db);background:var(--card-bg);box-shadow:0 1px 2px rgba(0,0,0,.05);font-weight:500}
.bpt-kunci .btn-default:hover{background:var(--gray-100,#f3f4f6);border-color:var(--gray-400,#9ca3af)}
.bpt-kunci .hapus{font-size:var(--text-xs);color:var(--red-600,#dc2626);cursor:pointer;background:var(--card-bg);border:1px solid var(--red-200,#fecaca);border-radius:var(--border-radius-sm,6px);padding:2px 8px}
.bpt-kunci .hapus:hover{background:var(--red-50,#fef2f2);border-color:var(--red-400,#f87171)}
.bpt-kunci .tombol{display:flex;gap:6px}
.bpt-kunci .hasil{font-size:var(--text-sm);margin-top:6px}
.bpt-kunci .hasil.ok{color:var(--green-600)}
.bpt-kunci .hasil.gagal{color:var(--red-600)}
.bpt-kunci .hasil.proses{color:var(--text-muted)}
@media (max-width:640px){.bpt-kunci .kartu{flex-direction:column;align-items:stretch}.bpt-kunci .aksi{align-items:flex-start}}`;

function ubah(page, k, hapus) {
	const suara = k.nama === "elevenlabs_voice_id" && !hapus;
	const fields = [];
	if (suara) {
		fields.push(
			{
				fieldname: "pilih",
				label: "Suara",
				fieldtype: "Select",
				options: [...SUARA.map((v) => `${v.nama} (${v.ket})`), LAIN].join("\n"),
				default: `${SUARA[0].nama} (${SUARA[0].ket})`,
				reqd: 1,
			},
			{ fieldname: "id_lain", label: "ID suara", fieldtype: "Data", depends_on: `eval:doc.pilih=='${LAIN}'`,
				description: "Dari elevenlabs.io > Voices > ikon salin ID." },
		);
	} else if (!hapus) {
		fields.push({ fieldname: "pwd_kunci", label: k.label, fieldtype: "Password", reqd: 1, description: k.ket });
	}
	fields.push(
		{ fieldname: "pwd_sandi", label: "Kata sandi akun Anda", fieldtype: "Password", reqd: 1,
			description: "Untuk memastikan yang mengganti benar-benar Anda." },
		{ fieldname: "galat", fieldtype: "HTML" },
	);
	const d = new frappe.ui.Dialog({
		title: "Kunci API", // the real title below, escaped: set_title writes HTML
		fields,
		primary_action_label: hapus ? "Hapus" : "Simpan",
		primary_action: (v) => {
			salah("");
			let isi = v.pwd_kunci || "";
			let kosongkan = hapus;
			if (suara) {
				const p = SUARA.find((s) => v.pilih === `${s.nama} (${s.ket})`);
				if (p) {
					isi = p.id;
					kosongkan = !p.id; // Charlie is the code's default: no id stored
				} else isi = (v.id_lain || "").trim();
				if (!kosongkan && !isi) return salah("Isi ID suara.");
			}
			d.disable_primary_action();
			panggil("simpan", { nama: k.nama, pwd_kunci: isi, pwd_sandi: v.pwd_sandi, hapus: kosongkan ? 1 : 0 }, "POST")
				.then((daftar) => {
					d.hide();
					frappe.show_alert({ message: frappe.utils.escape_html(k.label) + (hapus ? " dihapus." : " tersimpan."), indicator: "green" }, 7);
					tampil(page, daftar);
					if (!kosongkan || k.nama === SUARA_ID) tesKunci(page, k.nama); // a new key (or voice) is tested at once
					else delete HASIL[k.nama];
				})
				.catch((t) => salah(t))
				.finally(() => {
					lupakan();
					d.enable_primary_action();
				});
		},
	});
	d.set_title(frappe.utils.escape_html((hapus ? "Hapus " : k.terisi ? "Ganti " : "Isi ") + k.label));
	if (hapus) d.get_primary_btn().removeClass("btn-primary").addClass("btn-danger");
	const kotak = document.createElement("div");
	kotak.style.color = "var(--red-600)";
	d.fields_dict.galat.$wrapper.get(0).append(kotak);
	if (hapus) {
		const p = document.createElement("p");
		p.textContent = k.label + " akan dikosongkan. Fitur yang memakainya berhenti sampai diisi lagi.";
		d.fields_dict.galat.$wrapper.get(0).prepend(p);
	}
	const salah = (t) => (kotak.textContent = t || "");
	// ControlPassword posts what is typed to test_password_strength on every keyup (leak hunt 2026-11-19): off
	for (const f of ["pwd_sandi", "pwd_kunci"]) d.fields_dict[f]?.disable_password_checks();
	d.fields_dict.pwd_sandi.$input.attr("autocomplete", "current-password");
	if (d.fields_dict.pwd_kunci) d.fields_dict.pwd_kunci.$input.attr("autocomplete", "new-password");
	d.onhide = () => {
		d.$wrapper.find("input").val("");
		lupakan();
	};
	d.show();
}

// the last test result per key, kept across re-renders: {ok: true|false|null, pesan} or {proses: true}
const HASIL = {};
const SUARA_KUNCI = "elevenlabs_api_key";
const SUARA_ID = "elevenlabs_voice_id";

function tesKunci(page, nama) {
	HASIL[nama] = { proses: true };
	tampil(page, page.daftar);
	return panggil("tes", { nama }, "POST")
		.then((h) => (HASIL[nama] = h || { ok: false, pesan: "Tes gagal dijalankan." }))
		.catch((t) => (HASIL[nama] = { ok: false, pesan: t }))
		.finally(() => {
			// the voice and the ElevenLabs key are one call: the same result for both cards
			if (nama === SUARA_KUNCI || nama === SUARA_ID) HASIL[nama === SUARA_KUNCI ? SUARA_ID : SUARA_KUNCI] = HASIL[nama];
			tampil(page, page.daftar);
		});
}

async function tesSemua(page) {
	const daftar = page.daftar;
	if (!Array.isArray(daftar)) return;
	page.btn_primary?.prop("disabled", true);
	try {
		for (const k of daftar) {
			if (k.nama === SUARA_ID || !k.terisi) continue; // the voice rides on the key's test; an empty key: nothing
			await tesKunci(page, k.nama);
		}
	} finally {
		page.btn_primary?.prop("disabled", false);
	}
	const gagal = daftar.filter((k) => HASIL[k.nama]?.ok === false).length;
	frappe.show_alert({ message: gagal ? gagal + " kunci bermasalah." : "Semua kunci yang terisi berfungsi.", indicator: gagal ? "red" : "green" }, 7);
}

function el(tag, kelas, teks) {
	const e = document.createElement(tag);
	if (kelas) e.className = kelas;
	if (teks != null) e.textContent = teks;
	return e;
}

function tampil(page, daftar) {
	page.daftar = daftar;
	const wadah = page.main.get(0);
	wadah.replaceChildren();
	const akar = el("div", "bpt-kunci");
	akar.append(el("style", null, CSS));
	akar.append(el("p", "kop",
		"Kunci untuk layanan luar yang dipakai aplikasi. Isinya tidak bisa dilihat lagi setelah disimpan, hanya 4 karakter terakhir. Setiap perubahan minta kata sandi Anda dan berlaku paling lambat 1 menit. Tekan Tes semua sebelum aplikasi dipakai."));
	wadah.append(akar);
	if (!Array.isArray(daftar)) {
		const p = el("p", null, daftar || "Daftar kunci belum bisa dimuat.");
		p.style.color = "var(--red-600)";
		akar.append(p);
		return;
	}
	let bagian = null;
	for (const k of daftar) {
		if (k.bagian !== bagian) {
			bagian = k.bagian;
			akar.append(el("h4", null, bagian));
		}
		const kartu = el("div", "kartu");
		const isi = el("div", "isi");
		const judul = el("div", "judul", k.label);
		let status;
		if (k.nama === "elevenlabs_voice_id") {
			status = k.terisi ? namaSuara(k.akhir) || "ID …" + k.akhir : "Charlie (bawaan)";
			judul.append(el("span", "indicator-pill " + (k.terisi ? "green" : "gray"), status));
		} else {
			judul.append(el("span", "indicator-pill " + (k.terisi ? "green" : "gray"), k.terisi ? "Terisi ••••" + k.akhir : "Belum diisi"));
		}
		isi.append(judul, el("div", "ket", k.ket));
		const h = HASIL[k.nama];
		if (h) {
			const teks = h.proses ? "Mengetes…" : (h.ok ? "✓ " : h.ok === false ? "✗ " : "") + h.pesan;
			isi.append(el("div", "hasil " + (h.proses ? "proses" : h.ok ? "ok" : h.ok === false ? "gagal" : ""), teks));
		}
		const aksi = el("div", "aksi");
		const tombol = el("div", "tombol");
		if (k.terisi || k.nama === SUARA_ID) {
			const t = el("button", "btn btn-sm btn-default", "Tes");
			t.disabled = !!h?.proses;
			t.onclick = () => tesKunci(page, k.nama);
			tombol.append(t);
		}
		const utama = el("button", "btn btn-sm " + (k.terisi ? "btn-default" : "btn-primary"),
			k.nama === "elevenlabs_voice_id" ? "Pilih suara" : k.terisi ? "Ganti" : "Isi");
		utama.onclick = () => ubah(page, k, false);
		tombol.append(utama);
		aksi.append(tombol);
		if (k.terisi) {
			const h = el("button", "hapus", k.nama === "elevenlabs_voice_id" ? "Kembali ke Charlie" : "Hapus");
			h.onclick = () => ubah(page, k, true);
			aksi.append(h);
		}
		kartu.append(isi, aksi);
		akar.append(kartu);
	}
}

frappe.pages["kunci-api"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Kunci API", single_column: true });
	page.set_primary_action("Tes semua", () => tesSemua(page));
	wrapper.kunci_page = page;
};

frappe.pages["kunci-api"].on_page_show = function (wrapper) {
	const page = wrapper.kunci_page;
	panggil("daftar", {}, "GET").then((d) => tampil(page, d)).catch((t) => tampil(page, t));
};
