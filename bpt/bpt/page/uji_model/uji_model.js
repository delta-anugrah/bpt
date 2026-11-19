// Uji Model (System Manager, modes tunggal/sumber; bpt/uji_model.py, Abel 2026-11-19): up to 10 panoramas, several
// models, their reads side by side per photo and a summary per model. Every value goes in through textContent; a
// refusal is a line on the page, never an error dialog (Jesse 2026-10-21).
const UM = "bpt.uji_model.";
const TUNGGU_DETIK = 1250; // the job's timeout (uji_model.WAKTU_JOB) and a margin: past it an unanswered call is marked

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
.bpt-uji h5{font-size:var(--text-base);font-weight:600;margin:var(--margin-md) 0 var(--margin-xs)}
.bpt-uji .baris{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end}
.bpt-uji .baris label{display:flex;flex-direction:column;gap:4px;font-size:var(--text-sm);color:var(--text-muted)}
.bpt-uji .model{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:8px}
.bpt-uji .pilih{display:flex;gap:10px;align-items:flex-start;border:1px solid var(--border-color);border-radius:var(--border-radius-md);
 padding:10px 12px;background:var(--card-bg);cursor:pointer}
.bpt-uji .pilih.mati{opacity:.55;cursor:not-allowed}
.bpt-uji .pilih input{margin-top:3px}
.bpt-uji .ket{color:var(--text-muted);font-size:var(--text-sm)}
.bpt-uji .kecil{display:flex;gap:8px;flex-wrap:wrap;margin-top:8px}
.bpt-uji .kecil figure{margin:0;font-size:var(--text-xs);color:var(--text-muted);max-width:220px}
.bpt-uji .kecil img{width:220px;height:auto;border:1px solid var(--border-color);border-radius:var(--border-radius-sm);display:block}
.bpt-uji .gambar{max-width:100%;border:1px solid var(--border-color);border-radius:var(--border-radius-md);margin:4px 0 6px}
.bpt-uji table{width:100%;border-collapse:collapse;font-size:var(--text-sm)}
.bpt-uji th,.bpt-uji td{border-bottom:1px solid var(--border-color);padding:8px 6px;text-align:left;vertical-align:top}
.bpt-uji th{color:var(--text-muted);font-weight:500}
.bpt-uji td.angka{font-variant-numeric:tabular-nums;white-space:nowrap}
.bpt-uji .ok{color:var(--green-600)}
.bpt-uji .salah{color:var(--red-600)}
.bpt-uji .proses{color:var(--text-muted)}
.bpt-uji .pesan{color:var(--red-600);margin-top:8px}
.bpt-uji .tabel{overflow-x:auto}
.bpt-uji .foto{border-top:1px solid var(--border-color);padding-top:var(--padding-sm);margin-top:var(--margin-md)}`;

// the typed answer, normalised like baca_manual.normal_nrp / normal_prod, to mark each read right or wrong
const angka = (s) => (s || "").replace(/\D/g, "");
function prodDari(s) {
	const m = /(\d{1,2})\D*(\d{4})/.exec(s || "");
	return m ? m[1].padStart(2, "0") + "-" + m[2] : "";
}
const prodHasil = (h) => (h.prod || "").replace(/^PROD /, "");

function bangun(page) {
	const wadah = page.main.get(0);
	wadah.replaceChildren();
	const akar = el("div", "bpt-uji");
	akar.append(el("style", null, CSS));
	akar.append(el("p", "kop",
		"Unggah satu atau beberapa panorama tabung, centang model yang mau dibandingkan, lalu tekan Baca. Setiap model membaca gambar yang sama dengan perintah yang sama seperti di lini. Hasil tidak disimpan sebagai retest dan tidak masuk batas harian, tapi biaya panggilannya tetap terpakai (jumlah foto × jumlah model)."));
	wadah.append(akar);
	const s = (page.uji = { akar, pilih: new Set(), hasil: {}, gambar: [], nama: [], maks: 10, maksMb: 5 });

	akar.append(el("h4", null, "1. Gambar"));
	const baris = el("div", "baris");
	const berkas = el("input");
	berkas.type = "file";
	berkas.accept = "image/jpeg,image/png";
	berkas.multiple = true;
	const tumpuk = el("input");
	tumpuk.type = "checkbox";
	tumpuk.checked = true;
	const labelTumpuk = el("label");
	labelTumpuk.style.flexDirection = "row";
	labelTumpuk.style.alignItems = "center";
	labelTumpuk.append(tumpuk, el("span", null, " Potong jadi 4 strip seperti di lini (disarankan)"));
	baris.append(berkas, labelTumpuk);
	const kecil = el("div", "kecil");
	s.infoGambar = el("div", "ket");
	akar.append(baris, s.infoGambar, kecil);
	s.tumpuk = tumpuk;
	berkas.onchange = async () => {
		const f = [...berkas.files];
		s.gambar = [];
		s.nama = [];
		kecil.replaceChildren();
		s.infoGambar.textContent = "";
		if (!f.length) return;
		if (f.length > s.maks) return galat(page, `Paling banyak ${s.maks} gambar sekali uji.`);
		const besar = f.find((x) => x.size > s.maksMb * 1024 * 1024);
		if (besar) return galat(page, `${besar.name}: paling besar ${s.maksMb} MB per gambar.`);
		const baca = (x) => new Promise((ok, gagal) => {
			const r = new FileReader();
			r.onload = () => ok(r.result);
			r.onerror = gagal;
			r.readAsDataURL(x);
		});
		try {
			s.gambar = await Promise.all(f.map(baca));
		} catch (x) {
			s.gambar = [];
			return galat(page, "Gambar tidak bisa dibaca.");
		}
		s.nama = f.map((x) => x.name);
		for (let i = 0; i < f.length; i++) {
			const fig = el("figure");
			const img = el("img");
			img.src = s.gambar[i];
			fig.append(img, el("figcaption", null, `${i + 1}. ${s.nama[i]}`));
			kecil.append(fig);
		}
		galat(page, "");
		hitungBiaya(page);
	};

	akar.append(el("h4", null, "2. Jawaban benar (opsional, sama untuk semua foto; untuk menandai benar atau salah)"));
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
	s.tabel = el("div", "tabel");
	s.tabel.append(el("p", "ket", "Belum ada. Pilih gambar dan model, lalu tekan Baca."));
	akar.append(s.tabel);
}

function galat(page, t) {
	page.uji.pesan.textContent = t || "";
}

function hitungBiaya(page) {
	const s = page.uji;
	const n = s.gambar.length * s.pilih.size;
	s.infoGambar.textContent = s.gambar.length
		? `${s.gambar.length} gambar × ${s.pilih.size} model = ${n} panggilan.`
		: "";
}

function model(page, d) {
	const s = page.uji;
	s.daftar.replaceChildren();
	if (!d?.ok) {
		s.daftar.append(el("p", "pesan", d?.pesan || "Daftar model belum bisa dimuat."));
		page.btn_primary?.prop("disabled", true);
		return;
	}
	s.maks = d.maks_gambar || s.maks;
	s.maksMb = d.maks_mb || s.maksMb;
	for (const m of d.model) {
		const kotak = el("label", "pilih" + (m.kunci ? "" : " mati"));
		const cek = el("input");
		cek.type = "checkbox";
		cek.disabled = !m.kunci;
		cek.checked = m.kunci && (s.pilih.has(m.model) || (!s.pilih.size && m.model === d.dipakai));
		if (cek.checked) s.pilih.add(m.model);
		cek.onchange = () => {
			cek.checked ? s.pilih.add(m.model) : s.pilih.delete(m.model);
			hitungBiaya(page);
		};
		const isi = el("div");
		isi.append(el("div", null, m.model + (m.model === d.dipakai ? " (dipakai di lini)" : "")));
		isi.append(el("div", "ket", m.penyedia + (m.kunci ? "" : ": kunci belum diisi (Developer > Kunci API)")));
		kotak.append(cek, isi);
		s.daftar.append(kotak);
	}
	hitungBiaya(page);
}

function sel(teks, benar, cocok) {
	const td = el("td", "angka", teks || "(kosong)");
	if (benar) {
		td.className += cocok ? " ok" : " salah";
		td.textContent += cocok ? " ✓" : " ✗";
	}
	return td;
}

function tabel(page) {
	const s = page.uji;
	if (!s.urut) return;
	const nrpBenar = angka(s.nrp.value);
	const prodBenar = prodDari(s.prod.value);
	const isi = [];

	// summary per model: over the photos it answered
	const ring = el("table");
	const kr = el("tr");
	for (const h of ["Model", "Selesai", "NRP benar", "Tanggal benar", "Lolos format", "Rata-rata waktu", "Biaya"]) kr.append(el("th", null, h));
	ring.append(kr);
	let total = 0;
	for (const m of s.urut) {
		const semua = s.uji.map((_, i) => s.hasil[`${i}|${m}`]).filter(Boolean);
		const ok = semua.filter((h) => h.ok);
		const biaya = ok.reduce((a, h) => a + (h.biaya || 0), 0);
		total += biaya;
		const waktu = semua.filter((h) => h.detik != null);
		const tr = el("tr");
		tr.append(
			el("td", null, m),
			el("td", "angka", `${semua.length}/${s.uji.length}` + (semua.length - ok.length ? ` (${semua.length - ok.length} gagal)` : "")),
			el("td", "angka", nrpBenar ? `${ok.filter((h) => angka(h.nrp) === nrpBenar).length}/${s.uji.length}` : "-"),
			el("td", "angka", prodBenar ? `${ok.filter((h) => prodHasil(h) === prodBenar).length}/${s.uji.length}` : "-"),
			el("td", "angka", `${ok.filter((h) => h.nrp && h.prod).length}/${s.uji.length}`),
			el("td", "angka", waktu.length ? (waktu.reduce((a, h) => a + h.detik, 0) / waktu.length).toFixed(1) + " dtk" : "-"),
			el("td", "angka", "US$ " + biaya.toFixed(4)),
		);
		ring.append(tr);
	}
	const kaki = el("tr");
	const td = el("td", "ket", "Total");
	td.colSpan = 6;
	kaki.append(td, el("td", "angka", "US$ " + total.toFixed(4)));
	ring.append(kaki);
	isi.push(el("h5", null, "Ringkasan per model"), ring, el("p", "ket",
		"Lolos format: NRP 3-3-6 dan bulan-tahun produksi terbaca tanpa ?, jadi di lini bacaan itu langsung dipakai. Selain itu di lini fotonya diteruskan ke grup Telegram."));

	// one table per photo
	s.uji.forEach((src, i) => {
		const blok = el("div", "foto");
		blok.append(el("h5", null, `Foto ${i + 1}${s.namaUji[i] ? ": " + s.namaUji[i] : ""}`));
		const img = el("img", "gambar");
		img.src = src; // the server's re-encoded data:image/jpeg URI
		blok.append(img);
		const t = el("table");
		const kepala = el("tr");
		for (const h of ["Model", "NRP", "Tanggal produksi", "Format", "Waktu", "Biaya"]) kepala.append(el("th", null, h));
		t.append(kepala);
		for (const m of s.urut) {
			const h = s.hasil[`${i}|${m}`];
			const tr = el("tr");
			tr.append(el("td", null, m));
			if (!h) {
				const c = el("td", "proses", s.habis ? "Tidak menjawab." : "Membaca…");
				c.colSpan = 5;
				tr.append(c);
			} else if (!h.ok) {
				const c = el("td", "salah", h.pesan);
				c.colSpan = 3;
				tr.append(c, el("td", "angka", h.detik != null ? h.detik + " dtk" : "-"), el("td", "angka", "-"));
			} else {
				tr.append(
					sel(h.no_seri, nrpBenar, angka(h.nrp) === nrpBenar),
					sel(h.produksi, prodBenar, prodHasil(h) === prodBenar),
					el("td", h.nrp && h.prod ? "ok" : "salah", h.nrp && h.prod ? "Lolos" : "Ragu: ke grup"),
					el("td", "angka", h.detik + " dtk"),
					el("td", "angka", "US$ " + (h.biaya || 0).toFixed(4)),
				);
			}
			t.append(tr);
		}
		blok.append(t);
		isi.push(blok);
	});
	s.tabel.replaceChildren(...isi);
}

async function baca(page) {
	const s = page.uji;
	galat(page, "");
	if (!s.gambar.length) return galat(page, "Pilih gambar dulu.");
	if (!s.pilih.size) return galat(page, "Centang minimal satu model.");
	clearInterval(s.jam);
	page.btn_primary?.prop("disabled", true);
	try {
		const r = await panggil("uji", { gambar: JSON.stringify(s.gambar), model: JSON.stringify([...s.pilih]), tumpuk: s.tumpuk.checked ? 1 : 0 }, "POST");
		if (!r?.ok) return galat(page, r?.pesan || "Tidak berhasil.");
		s.urut = [...s.pilih];
		s.uji = r.gambar;
		s.namaUji = [...s.nama];
		s.hasil = r.hasil || {};
		s.habis = false;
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
