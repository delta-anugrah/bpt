// Uji Model (System Manager, modes tunggal/sumber; bpt/uji_model.py, Abel 2026-11-19): one panorama, several models,
// their reads side by side. Every value goes in through textContent; a refusal is a line on the page, never an error
// dialog (Jesse 2026-10-21).
const UM = "bpt.uji_model.";
const MAKS_MB = 12;
const TUNGGU_DETIK = 150; // a job's timeout: past it an unanswered model is marked as such

function panggil(metode, args, tipe) {
	return new Promise((selesai, gagal) =>
		frappe.call({
			method: UM + metode,
			type: tipe,
			args,
			silent: true,
			callback: (r) => selesai(r.message),
			error_handlers: { PermissionError: () => gagal("Tidak diizinkan.") },
			error: (r) => gagal(r?.status === 429 ? "Terlalu sering, coba lagi beberapa menit lagi." : "Tidak berhasil. Coba lagi."),
		})
	);
}

function el(tag, kelas, teks) {
	const e = document.createElement(tag);
	if (kelas) e.className = kelas;
	if (teks != null) e.textContent = teks;
	return e;
}

const CSS = `
.bpt-uji{padding:var(--padding-md) 15px 24px}
.bpt-uji .kop{color:var(--text-muted);margin:0 0 var(--margin-lg)}
.bpt-uji h4{font-size:var(--text-md);font-weight:600;margin:var(--margin-lg) 0 var(--margin-sm)}
.bpt-uji .baris{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end}
.bpt-uji .baris label{display:flex;flex-direction:column;gap:4px;font-size:var(--text-sm);color:var(--text-muted)}
.bpt-uji .model{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:8px}
.bpt-uji .pilih{display:flex;gap:10px;align-items:flex-start;border:1px solid var(--border-color);border-radius:var(--border-radius-md);
 padding:10px 12px;background:var(--card-bg);cursor:pointer}
.bpt-uji .pilih.mati{opacity:.55;cursor:not-allowed}
.bpt-uji .pilih input{margin-top:3px}
.bpt-uji .ket{color:var(--text-muted);font-size:var(--text-sm)}
.bpt-uji .gambar{max-width:100%;border:1px solid var(--border-color);border-radius:var(--border-radius-md);margin-top:8px}
.bpt-uji table{width:100%;border-collapse:collapse;font-size:var(--text-sm)}
.bpt-uji th,.bpt-uji td{border-bottom:1px solid var(--border-color);padding:8px 6px;text-align:left;vertical-align:top}
.bpt-uji th{color:var(--text-muted);font-weight:500}
.bpt-uji td.angka{font-variant-numeric:tabular-nums;white-space:nowrap}
.bpt-uji .ok{color:var(--green-600)}
.bpt-uji .salah{color:var(--red-600)}
.bpt-uji .proses{color:var(--text-muted)}
.bpt-uji .pesan{color:var(--red-600);margin-top:8px}
.bpt-uji .tabel{overflow-x:auto}`;

// the typed answer, normalised like baca_manual.normal_nrp / normal_prod, to mark each model right or wrong
const angka = (s) => (s || "").replace(/\D/g, "");
function prodDari(s) {
	const m = /(\d{1,2})\D*(\d{4})/.exec(s || "");
	return m ? m[1].padStart(2, "0") + "-" + m[2] : "";
}

function bangun(page) {
	const wadah = page.main.get(0);
	wadah.replaceChildren();
	const akar = el("div", "bpt-uji");
	akar.append(el("style", null, CSS));
	akar.append(el("p", "kop",
		"Unggah satu panorama tabung, centang model yang mau dibandingkan, lalu tekan Baca. Setiap model membaca gambar yang sama dengan perintah yang sama seperti di lini. Hasil tidak disimpan sebagai retest dan tidak masuk batas harian, tapi biaya panggilannya tetap terpakai."));
	wadah.append(akar);
	const s = (page.uji = { akar, pilih: new Set(), hasil: {}, gambar: null });

	akar.append(el("h4", null, "1. Gambar"));
	const baris = el("div", "baris");
	const berkas = el("input");
	berkas.type = "file";
	berkas.accept = "image/jpeg,image/png";
	const tumpuk = el("input");
	tumpuk.type = "checkbox";
	tumpuk.checked = true;
	const labelTumpuk = el("label");
	labelTumpuk.style.flexDirection = "row";
	labelTumpuk.style.alignItems = "center";
	labelTumpuk.append(tumpuk, el("span", null, " Potong jadi 4 strip seperti di lini (disarankan)"));
	baris.append(berkas, labelTumpuk);
	const pratinjau = el("img", "gambar");
	pratinjau.hidden = true;
	akar.append(baris, pratinjau);
	s.tumpuk = tumpuk;
	berkas.onchange = () => {
		const f = berkas.files[0];
		s.gambar = null;
		pratinjau.hidden = true;
		if (!f) return;
		if (f.size > MAKS_MB * 1024 * 1024) return galat(page, `Gambar paling besar ${MAKS_MB} MB.`);
		const r = new FileReader();
		r.onload = () => {
			s.gambar = r.result;
			pratinjau.src = r.result;
			pratinjau.hidden = false;
			galat(page, "");
		};
		r.readAsDataURL(f);
	};

	akar.append(el("h4", null, "2. Jawaban benar (opsional, untuk menandai benar atau salah)"));
	const jb = el("div", "baris");
	const nrp = el("input", "form-control");
	nrp.placeholder = "106-002-170315";
	const prod = el("input", "form-control");
	prod.placeholder = "10-2017";
	const lNrp = el("label", null, "NRP");
	lNrp.append(nrp);
	const lProd = el("label", null, "Tanggal produksi");
	lProd.append(prod);
	jb.append(lNrp, lProd);
	akar.append(jb);
	s.nrp = nrp;
	s.prod = prod;
	nrp.oninput = prod.oninput = () => tabel(page);

	akar.append(el("h4", null, "3. Model"));
	s.daftar = el("div", "model");
	s.daftar.append(el("div", "bpt-memuat", "Memuat…"));
	akar.append(s.daftar);

	s.pesan = el("div", "pesan");
	akar.append(s.pesan);
	akar.append(el("h4", null, "Hasil"));
	s.lihat = el("div");
	s.tabel = el("div", "tabel");
	s.tabel.append(el("p", "ket", "Belum ada. Pilih gambar dan model, lalu tekan Baca."));
	akar.append(s.tabel, s.lihat);
}

function galat(page, t) {
	page.uji.pesan.textContent = t || "";
}

function model(page, d) {
	const s = page.uji;
	s.daftar.replaceChildren();
	if (!d?.ok) {
		s.daftar.append(el("p", "pesan", d?.pesan || "Daftar model belum bisa dimuat."));
		page.btn_primary?.prop("disabled", true);
		return;
	}
	for (const m of d.model) {
		const kotak = el("label", "pilih" + (m.kunci ? "" : " mati"));
		const cek = el("input");
		cek.type = "checkbox";
		cek.disabled = !m.kunci;
		cek.checked = m.kunci && (s.pilih.has(m.model) || (!s.pilih.size && m.model === d.dipakai));
		if (cek.checked) s.pilih.add(m.model);
		cek.onchange = () => (cek.checked ? s.pilih.add(m.model) : s.pilih.delete(m.model));
		const isi = el("div");
		isi.append(el("div", null, m.model + (m.model === d.dipakai ? " (dipakai di lini)" : "")));
		isi.append(el("div", "ket", m.penyedia + (m.kunci ? "" : ": kunci belum diisi (Developer > Kunci API)")));
		kotak.append(cek, isi);
		s.daftar.append(kotak);
	}
}

function tabel(page) {
	const s = page.uji;
	if (!s.urut) return;
	const nrpBenar = angka(s.nrp.value);
	const prodBenar = prodDari(s.prod.value);
	const t = el("table");
	const kepala = el("tr");
	for (const h of ["Model", "NRP", "Tanggal produksi", "Format", "Waktu", "Biaya"]) kepala.append(el("th", null, h));
	t.append(kepala);
	let total = 0;
	for (const m of s.urut) {
		const h = s.hasil[m];
		const tr = el("tr");
		tr.append(el("td", null, m));
		if (!h) {
			const td = el("td", "proses", s.habis ? "Tidak menjawab." : "Membaca…");
			td.colSpan = 5;
			tr.append(td);
		} else if (!h.ok) {
			const td = el("td", "salah", h.pesan);
			td.colSpan = 3;
			tr.append(td, el("td", "angka", h.detik != null ? h.detik + " dtk" : "-"), el("td", "angka", "-"));
		} else {
			total += h.biaya || 0;
			const sel = (teks, benar, cocok) => {
				const td = el("td", "angka", teks || "(kosong)");
				if (benar) td.className += cocok ? " ok" : " salah";
				if (benar) td.textContent += cocok ? " ✓" : " ✗";
				return td;
			};
			tr.append(
				sel(h.no_seri, nrpBenar, angka(h.nrp) === nrpBenar),
				sel(h.produksi, prodBenar, (h.prod || "").replace(/^PROD /, "") === prodBenar),
				el("td", h.nrp && h.prod ? "ok" : "salah", h.nrp && h.prod ? "Lolos" : "Ragu: ke grup"),
				el("td", "angka", h.detik + " dtk"),
				el("td", "angka", "US$ " + (h.biaya || 0).toFixed(4)),
			);
		}
		t.append(tr);
	}
	const kaki = el("tr");
	const td = el("td", "ket", "Total");
	td.colSpan = 5;
	kaki.append(td, el("td", "angka", "US$ " + total.toFixed(4)));
	t.append(kaki);
	s.tabel.replaceChildren(t, el("p", "ket",
		"Format Lolos: NRP 3-3-6 dan bulan-tahun produksi terbaca tanpa ?, jadi di lini bacaan itu langsung dipakai. Ragu: di lini fotonya diteruskan ke grup Telegram."));
}

async function baca(page) {
	const s = page.uji;
	galat(page, "");
	if (!s.gambar) return galat(page, "Pilih gambar dulu.");
	if (!s.pilih.size) return galat(page, "Centang minimal satu model.");
	clearInterval(s.jam);
	page.btn_primary?.prop("disabled", true);
	try {
		const r = await panggil("uji", { gambar: s.gambar, model: JSON.stringify([...s.pilih]), tumpuk: s.tumpuk.checked ? 1 : 0 }, "POST");
		if (!r?.ok) return galat(page, r?.pesan || "Tidak berhasil.");
		s.urut = [...s.pilih];
		s.hasil = r.hasil || {};
		s.habis = false;
		const lihat = el("img", "gambar");
		lihat.src = r.gambar;
		s.lihat.replaceChildren(el("h4", null, "Yang dilihat model"), lihat);
		tabel(page);
		const mulai = Date.now();
		const tanya = async () => {
			if (page.uji !== s) return clearInterval(s.jam);
			try {
				const h = await panggil("hasil", { id: r.id }, "GET");
				if (!h?.ok) {
					clearInterval(s.jam);
					return galat(page, h?.pesan || "Hasil tidak bisa dimuat.");
				}
				s.hasil = h.hasil;
				if (h.selesai) clearInterval(s.jam);
			} catch (t) {
				galat(page, t);
			}
			if (Date.now() - mulai > TUNGGU_DETIK * 1000) {
				clearInterval(s.jam);
				s.habis = true;
			}
			tabel(page);
		};
		s.jam = setInterval(tanya, 2000);
	} catch (t) {
		galat(page, t);
	} finally {
		page.btn_primary?.prop("disabled", false);
	}
}

frappe.pages["uji-model"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Uji Model", single_column: true });
	page.set_primary_action("Baca", () => baca(page));
	wrapper.uji_page = page;
	bangun(page);
};

frappe.pages["uji-model"].on_page_show = function (wrapper) {
	const page = wrapper.uji_page;
	panggil("daftar", {}, "GET").then((d) => model(page, d)).catch((t) => model(page, { ok: false, pesan: t }));
};
