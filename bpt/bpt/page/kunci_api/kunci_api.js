// Kunci API (System Manager, modes tunggal/sumber; bpt/kunci_api.py, Abel 2026-11-19). Write-only: the server sends
// set/empty and the last 4 characters, never a key. Every value goes in through textContent; a refusal is a line in
// the dialog or an alert, never an error dialog (Jesse 2026-10-21). Look: fiori_developer.bundle.css.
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

function ubah(page, k, hapus) {
	const fields = [];
	if (!hapus) fields.push({ fieldname: "pwd_kunci", label: k.label, fieldtype: "Password", reqd: 1, description: k.ket });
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
			const isi = v.pwd_kunci || "";
			const kosongkan = hapus;
			d.disable_primary_action();
			panggil("simpan", { nama: k.nama, pwd_kunci: isi, pwd_sandi: v.pwd_sandi, hapus: kosongkan ? 1 : 0 }, "POST")
				.then((daftar) => {
					d.hide();
					frappe.show_alert({ message: frappe.utils.escape_html(k.label) + (hapus ? " dihapus." : " tersimpan."), indicator: "green" }, 7);
					tampil(page, daftar);
					if (!kosongkan) tesKunci(page, k.nama); // a new key is tested at once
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
	// removing a key is rare and stops a feature: a quiet button in Ganti's dialog, not one on every row (2026-12-26)
	if (!hapus && k.terisi) {
		d.set_secondary_action_label("Hapus kunci");
		d.set_secondary_action(() => {
			d.hide();
			ubah(page, k, true);
		});
		d.get_secondary_btn().addClass("hapus-kunci");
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

function tesKunci(page, nama) {
	HASIL[nama] = { proses: true };
	tampil(page, page.daftar);
	return panggil("tes", { nama }, "POST")
		.then((h) => (HASIL[nama] = h || { ok: false, pesan: "Tes gagal dijalankan." }))
		.catch((t) => (HASIL[nama] = { ok: false, pesan: t }))
		.finally(() => tampil(page, page.daftar));
}

async function tesSemua(page) {
	const daftar = page.daftar;
	if (!Array.isArray(daftar)) return;
	page.btn_primary?.prop("disabled", true);
	try {
		for (const k of daftar) {
			if (!k.terisi) continue; // an empty key: nothing to test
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
	const terisi = Array.isArray(daftar) ? `${daftar.filter((k) => k.terisi).length} dari ${daftar.length} terisi. ` : "";
	akar.append(bpt.fiori.kepala("Kunci API", `${terisi}Kunci layanan luar. Setelah disimpan hanya 4 karakter terakhir yang terlihat; perubahan berlaku paling lambat 1 menit.`));
	wadah.append(akar);
	if (!Array.isArray(daftar)) {
		const p = el("p", null, daftar || "Daftar kunci belum bisa dimuat.");
		p.className = "fio-galat";
		akar.append(p);
		return;
	}
	let bagian = null;
	let kotak = null;
	for (const k of daftar) {
		if (k.bagian !== bagian) {
			bagian = k.bagian;
			kotak = el("div", "fio-kartu");
			const atas = el("div", "fio-toolbar");
			atas.append(el("h3", "fio-toolbar-judul", bagian));
			kotak.append(atas);
			akar.append(kotak);
		}
		const kartu = el("div", "kartu");
		const isi = el("div", "isi");
		const judul = el("div", "judul", k.label);
		judul.append(el("span", "indicator-pill " + (k.terisi ? "green" : "gray"), k.terisi ? "Terisi ••••" + k.akhir : "Belum diisi"));
		isi.append(judul, el("div", "ket", k.ket.split(". ")[0].replace(/\.?$/, "."))); // the whole text is in the dialog
		const h = HASIL[k.nama];
		if (h) {
			const teks = h.proses ? "Mengetes…" : (h.ok ? "✓ " : h.ok === false ? "✗ " : "") + h.pesan;
			isi.append(el("div", "hasil " + (h.proses ? "proses" : h.ok ? "ok" : h.ok === false ? "gagal" : ""), teks));
		}
		const tombol = el("div", "tombol");
		if (k.terisi) {
			const t = el("button", "btn btn-sm btn-default", "Tes");
			t.disabled = !!h?.proses;
			t.onclick = () => tesKunci(page, k.nama);
			tombol.append(t);
		}
		const utama = el("button", "btn btn-sm btn-default", k.terisi ? "Ganti" : "Isi");
		utama.onclick = () => ubah(page, k, false);
		tombol.append(utama);
		kartu.append(isi, tombol);
		kotak.append(kartu);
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
