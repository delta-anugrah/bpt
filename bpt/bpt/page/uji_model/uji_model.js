// Uji Model (System Manager, modes tunggal/sumber; bpt/uji_model.py, Abel 2026-11-19): up to 10 panoramas, several
// models, their reads side by side per photo and a summary per model. Price tags and an estimate before Baca (so a
// developer stays in budget), a right answer per photo, a progress line while the job runs (Baca disabled), and
// sortable Format, Waktu and Biaya columns. Every value goes in through textContent; a refusal is a line on the page,
// never an error dialog (Jesse 2026-10-21).
const UM = "bpt.uji_model.";
const TUNGGU_DETIK = 1250; // the job's timeout (uji_model.WAKTU_JOB) and a margin: past it an unanswered call is marked
const WARNA = { Mahal: "red", Sedang: "orange", Murah: "green" };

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

const usd = (x) => "US$ " + (x || 0).toFixed(4);

const CSS = `
.bpt-uji{padding:var(--padding-md) 15px 24px}
.bpt-uji .kop{color:var(--text-muted);margin:0 0 var(--margin-lg)}
.bpt-uji h4{font-size:var(--text-md);font-weight:600;margin:var(--margin-lg) 0 var(--margin-sm)}
.bpt-uji h5{font-size:var(--text-base);font-weight:600;margin:var(--margin-md) 0 var(--margin-xs)}
.bpt-uji input[type=file]{font-size:var(--text-sm);color:var(--text-muted)}
.bpt-uji input[type=file]::file-selector-button,.bpt-uji .btn-default{border:1px solid var(--gray-300,#d1d5db);background:var(--card-bg);
 box-shadow:0 1px 2px rgba(0,0,0,.05);font-weight:500;color:var(--text-color);border-radius:var(--border-radius-sm,6px);cursor:pointer}
.bpt-uji input[type=file]::file-selector-button{padding:5px 12px;margin-right:10px}
.bpt-uji input[type=file]::file-selector-button:hover,.bpt-uji .btn-default:hover{background:var(--gray-100,#f3f4f6);border-color:var(--gray-400,#9ca3af)}
.bpt-uji .baris{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end}
.bpt-uji .baris label{display:flex;flex-direction:column;gap:4px;font-size:var(--text-sm);color:var(--text-muted)}
.bpt-uji .model{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:8px}
.bpt-uji .pilih{display:flex;gap:10px;align-items:flex-start;border:1px solid var(--border-color);border-radius:var(--border-radius-md);
 padding:10px 12px;background:var(--card-bg);cursor:pointer}
.bpt-uji .pilih.mati{opacity:.55;cursor:not-allowed}
.bpt-uji .pilih.mahal{border-color:var(--red-300)}
.bpt-uji .pilih input{margin-top:3px}
.bpt-uji .pilih .judul{display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.bpt-uji .ket{color:var(--text-muted);font-size:var(--text-sm)}
.bpt-uji .perkiraan{font-size:var(--text-sm);margin-top:8px}
.bpt-uji .perkiraan.mahal{color:var(--red-600);font-weight:600}
.bpt-uji .foto-isi{display:flex;flex-direction:column;gap:10px;margin-top:8px}
.bpt-uji .foto-isi .satu{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-end;border:1px solid var(--border-color);
 border-radius:var(--border-radius-md);padding:8px 10px}
.bpt-uji .foto-isi figure{margin:0;font-size:var(--text-xs);color:var(--text-muted);flex:1 1 260px;min-width:0}
.bpt-uji .foto-isi img{width:100%;height:auto;border:1px solid var(--border-color);border-radius:var(--border-radius-sm);display:block}
.bpt-uji .foto-isi input{width:170px}
.bpt-uji .salin{font-size:var(--text-xs);background:none;border:0;padding:0;color:var(--text-muted);text-decoration:underline;cursor:pointer}
.bpt-uji .gambar{max-width:100%;border:1px solid var(--border-color);border-radius:var(--border-radius-md);margin:4px 0 6px}
.bpt-uji table{width:100%;border-collapse:collapse;font-size:var(--text-sm)}
.bpt-uji th,.bpt-uji td{border-bottom:1px solid var(--border-color);padding:8px 6px;text-align:left;vertical-align:top}
.bpt-uji th{color:var(--text-muted);font-weight:500}
.bpt-uji th.urut{cursor:pointer;user-select:none;white-space:nowrap}
.bpt-uji th.urut:hover{color:var(--text-color)}
.bpt-uji td.angka{font-variant-numeric:tabular-nums;white-space:nowrap}
.bpt-uji .ok{color:var(--green-600)}
.bpt-uji .salah{color:var(--red-600)}
.bpt-uji .proses{color:var(--text-muted)}
.bpt-uji .pesan{color:var(--red-600);margin-top:8px}
.bpt-uji .tabel{overflow-x:auto}
.bpt-uji .jalan{display:flex;align-items:center;gap:10px;padding:10px 12px;border:1px solid var(--border-color);
 border-radius:var(--border-radius-md);background:var(--subtle-fg);margin-bottom:var(--margin-sm)}
.bpt-uji .jalan::before{content:"";width:28px;height:28px;flex:none;background:url("/assets/bpt/images/perta-pas-mark.svg") center/contain no-repeat;
 animation:bpt-denyut 1.4s ease-in-out infinite}
@media (prefers-reduced-motion:reduce){.bpt-uji .jalan::before{animation:none}}
.bpt-uji .foto{border-top:1px solid var(--border-color);padding-top:var(--padding-sm);margin-top:var(--margin-md)}`;

// a typed answer, normalised like baca_manual.normal_nrp / normal_prod, to mark each read right or wrong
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
		"Unggah satu atau beberapa panorama tabung, centang model yang mau dibandingkan, lalu tekan Baca. Setiap model membaca gambar yang sama dengan perintah yang sama seperti di lini. Hasil tidak disimpan sebagai retest dan tidak masuk batas harian, tapi biaya panggilannya tetap terpakai (jumlah foto × jumlah model): perhatikan label Mahal dan perkiraan biaya sebelum menekan Baca."));
	wadah.append(akar);
	const s = (page.uji = {
		akar, pilih: new Set(), model: {}, hasil: {}, gambar: [], nama: [], jawab: [], maks: 10, maksMb: 5,
		urut: { kolom: null, naik: true }, sibuk: false,
	});

	akar.append(el("h4", null, "1. Gambar dan jawaban benar"));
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
	akar.append(baris, el("div", "ket",
		"Jawaban benar per foto boleh dikosongkan; kalau diisi, tiap bacaan ditandai ✓ atau ✗ dan dihitung di ringkasan."));
	s.fotoIsi = el("div", "foto-isi");
	akar.append(s.fotoIsi);
	s.tumpuk = tumpuk;
	berkas.onchange = async () => {
		const f = [...berkas.files];
		s.gambar = [];
		s.nama = [];
		s.jawab = [];
		s.fotoIsi.replaceChildren();
		perkiraan(page);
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
		s.jawab = f.map(() => ({ nrp: "", prod: "" }));
		isiFoto(page);
		galat(page, "");
		perkiraan(page);
	};

	akar.append(el("h4", null, "2. Model"));
	s.daftar = el("div", "model");
	s.daftar.append(el("div", "bpt-memuat", "Memuat…"));
	akar.append(s.daftar);
	s.infoBiaya = el("div", "perkiraan");
	akar.append(s.infoBiaya);

	s.pesan = el("div", "pesan");
	akar.append(s.pesan);
	akar.append(el("h4", null, "Hasil"));
	s.tabel = el("div", "tabel");
	s.tabel.append(el("p", "ket", "Belum ada. Pilih gambar dan model, lalu tekan Baca."));
	akar.append(s.tabel);
}

// one row per photo: its thumbnail and its own right answer (photos of different cylinders have different NRPs)
function isiFoto(page) {
	const s = page.uji;
	s.fotoIsi.replaceChildren();
	s.gambar.forEach((src, i) => {
		const satu = el("div", "satu");
		const fig = el("figure");
		const img = el("img");
		img.src = src;
		fig.append(img, el("figcaption", null, `${i + 1}. ${s.nama[i]}`));
		const kolom = (label, kunci, contoh) => {
			const l = el("label", null, label);
			const inp = el("input", "form-control");
			inp.placeholder = contoh;
			inp.value = s.jawab[i][kunci];
			inp.oninput = () => {
				s.jawab[i][kunci] = inp.value;
				tabel(page);
			};
			l.append(inp);
			return l;
		};
		satu.append(fig, kolom("NRP benar", "nrp", "mis. 106-002-170315"), kolom("Produksi benar", "prod", "mis. 10-2017"));
		if (i === 0 && s.gambar.length > 1) {
			const salin = el("button", "salin", "Salin ke semua foto");
			salin.type = "button";
			salin.onclick = () => {
				s.jawab = s.jawab.map(() => ({ ...s.jawab[0] }));
				isiFoto(page);
				tabel(page);
			};
			satu.append(salin);
		}
		s.fotoIsi.append(satu);
	});
}

function galat(page, t) {
	page.uji.pesan.textContent = t || "";
}

// calls and their estimated cost before Baca (uji_model.PERKIRAAN: measured per photo, a guide, not a bill)
function perkiraan(page) {
	const s = page.uji;
	const n = s.gambar.length;
	const pilih = [...s.pilih];
	const total = pilih.reduce((a, m) => a + (s.model[m]?.perkiraan || 0) * n, 0);
	const mahal = pilih.filter((m) => s.model[m]?.tingkat === "Mahal");
	s.infoBiaya.className = "perkiraan" + (mahal.length ? " mahal" : "");
	s.infoBiaya.textContent = n && pilih.length
		? `${n} gambar × ${pilih.length} model = ${n * pilih.length} panggilan, perkiraan ${usd(total)}.` +
		  (mahal.length ? ` Model mahal dicentang: ${mahal.join(", ")}.` : "")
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
		s.model[m.model] = m;
		const kotak = el("label", "pilih" + (m.kunci ? "" : " mati") + (m.tingkat === "Mahal" ? " mahal" : ""));
		const cek = el("input");
		cek.type = "checkbox";
		cek.disabled = !m.kunci;
		cek.checked = m.kunci && (s.pilih.has(m.model) || (!s.pilih.size && m.model === d.dipakai));
		if (cek.checked) s.pilih.add(m.model);
		cek.onchange = () => {
			cek.checked ? s.pilih.add(m.model) : s.pilih.delete(m.model);
			perkiraan(page);
		};
		const isi = el("div");
		const judul = el("div", "judul");
		judul.append(el("span", null, m.model + (m.model === d.dipakai ? " (dipakai di lini)" : "")));
		if (m.tingkat) judul.append(el("span", "indicator-pill " + WARNA[m.tingkat], m.tingkat));
		isi.append(judul);
		isi.append(el("div", "ket", m.penyedia + (m.perkiraan != null ? ` · ±${usd(m.perkiraan)} per gambar` : "") +
			(m.kunci ? "" : " · kunci belum diisi (Developer > Kunci API)")));
		kotak.append(cek, isi);
		s.daftar.append(kotak);
	}
	perkiraan(page);
}

function sel(teks, benar, cocok) {
	const td = el("td", "angka", teks || "(kosong)");
	if (benar) {
		td.className += cocok ? " ok" : " salah";
		td.textContent += cocok ? " ✓" : " ✗";
	}
	return td;
}

// a sortable header: a click sorts by `kolom` low to high, a second click high to low (Abel 2026-11-19)
function kepala(page, judul, kolom) {
	const s = page.uji;
	if (!kolom) return el("th", null, judul);
	const aktif = s.urut.kolom === kolom;
	const th = el("th", "urut", judul + (aktif ? (s.urut.naik ? " ▲" : " ▼") : " ↕"));
	th.title = "Urutkan";
	th.onclick = () => {
		s.urut = { kolom, naik: aktif ? !s.urut.naik : true };
		tabel(page);
	};
	return th;
}

// rows sorted by the chosen column; a model with no number yet (reading, failed) stays last either way
function urutkan(page, baris, nilai) {
	const { kolom, naik } = page.uji.urut;
	if (!kolom) return baris;
	return [...baris].sort((a, b) => {
		const x = nilai(a, kolom), y = nilai(b, kolom);
		if (x == null || y == null) return (x == null) - (y == null);
		return naik ? x - y : y - x;
	});
}

function tabel(page) {
	const s = page.uji;
	if (!s.urutModel) return;
	const isi = [];
	const benarDi = (i) => ({ nrp: angka(s.jawab[i]?.nrp), prod: prodDari(s.jawab[i]?.prod) });
	const adaJawaban = s.jawab.some((j) => angka(j.nrp) || prodDari(j.prod));
	const n = s.uji.length;

	// summary per model, over the photos it answered
	const ringkas = s.urutModel.map((m) => {
		const semua = s.uji.map((_, i) => [i, s.hasil[`${i}|${m}`]]).filter(([, h]) => h);
		const ok = semua.filter(([, h]) => h.ok);
		const waktu = semua.filter(([, h]) => h.detik != null).map(([, h]) => h.detik);
		return {
			m,
			semua: semua.length,
			gagal: semua.length - ok.length,
			nrp: ok.filter(([i, h]) => benarDi(i).nrp && angka(h.nrp) === benarDi(i).nrp).length,
			prod: ok.filter(([i, h]) => benarDi(i).prod && prodHasil(h) === benarDi(i).prod).length,
			lolos: ok.filter(([, h]) => h.nrp && h.prod).length,
			waktu: waktu.length ? waktu.reduce((a, x) => a + x, 0) / waktu.length : null,
			biaya: ok.reduce((a, [, h]) => a + (h.biaya || 0), 0),
		};
	});
	// a model with no answer yet, or only failures, has nothing to rank by: last, like a failed call per photo
	const nilaiRingkas = (r, k) => {
		if (r.semua === r.gagal) return null;
		return k === "format" ? r.lolos / (r.semua - r.gagal) : k === "waktu" ? r.waktu : k === "biaya" ? r.biaya : null;
	};
	const ring = el("table");
	const kr = el("tr");
	kr.append(
		kepala(page, "Model"), kepala(page, "Selesai"), kepala(page, "NRP benar"), kepala(page, "Tanggal benar"),
		kepala(page, "Lolos format", "format"), kepala(page, "Rata-rata waktu", "waktu"), kepala(page, "Biaya", "biaya"),
	);
	ring.append(kr);
	let total = 0;
	for (const r of urutkan(page, ringkas, nilaiRingkas)) {
		total += r.biaya;
		const tr = el("tr");
		const pil = s.model[r.m]?.tingkat;
		const nama = el("td");
		nama.append(el("span", null, r.m + " "));
		if (pil) nama.append(el("span", "indicator-pill " + WARNA[pil], pil));
		tr.append(
			nama,
			el("td", "angka", `${r.semua}/${n}` + (r.gagal ? ` (${r.gagal} gagal)` : "")),
			el("td", "angka", adaJawaban ? `${r.nrp}/${n}` : "-"),
			el("td", "angka", adaJawaban ? `${r.prod}/${n}` : "-"),
			el("td", "angka", `${r.lolos}/${n}`),
			el("td", "angka", r.waktu != null ? r.waktu.toFixed(1) + " dtk" : "-"),
			el("td", "angka", usd(r.biaya)),
		);
		ring.append(tr);
	}
	const kaki = el("tr");
	const td = el("td", "ket", "Total");
	td.colSpan = 6;
	kaki.append(td, el("td", "angka", usd(total)));
	ring.append(kaki);

	const jumlah = s.urutModel.length * n;
	const masuk = Object.keys(s.hasil).length;
	if (s.sibuk) isi.push(el("div", "jalan", `Sedang membaca: ${masuk} dari ${jumlah} panggilan selesai. Tombol Baca aktif lagi setelah semua selesai.`));
	isi.push(el("h5", null, "Ringkasan per model"), ring, el("p", "ket",
		"Lolos format: NRP 3-3-6 dan bulan-tahun produksi terbaca tanpa ?, jadi di lini bacaan itu langsung dipakai. Selain itu di lini fotonya diteruskan ke grup Telegram. Klik judul Lolos format, Waktu atau Biaya untuk mengurutkan."));

	// one table per photo, sorted the same way
	const nilaiFoto = (h, k) => {
		if (!h?.ok) return null;
		return k === "format" ? (h.nrp && h.prod ? 1 : 0) : k === "waktu" ? h.detik : k === "biaya" ? h.biaya || 0 : null;
	};
	s.uji.forEach((src, i) => {
		const benar = benarDi(i);
		const blok = el("div", "foto");
		blok.append(el("h5", null, `Foto ${i + 1}${s.namaUji[i] ? ": " + s.namaUji[i] : ""}`));
		const img = el("img", "gambar");
		img.src = src; // the server's re-encoded data:image/jpeg URI
		blok.append(img);
		const t = el("table");
		const kp = el("tr");
		kp.append(
			kepala(page, "Model"), kepala(page, "NRP"), kepala(page, "Tanggal produksi"),
			kepala(page, "Format", "format"), kepala(page, "Waktu", "waktu"), kepala(page, "Biaya", "biaya"),
		);
		t.append(kp);
		const baris = s.urutModel.map((m) => ({ m, h: s.hasil[`${i}|${m}`] }));
		for (const { m, h } of urutkan(page, baris, (b, k) => nilaiFoto(b.h, k))) {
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
					sel(h.no_seri, benar.nrp, angka(h.nrp) === benar.nrp),
					sel(h.produksi, benar.prod, prodHasil(h) === benar.prod),
					el("td", h.nrp && h.prod ? "ok" : "salah", h.nrp && h.prod ? "Lolos" : "Ragu: ke grup"),
					el("td", "angka", h.detik + " dtk"),
					el("td", "angka", usd(h.biaya)),
				);
			}
			t.append(tr);
		}
		blok.append(t);
		isi.push(blok);
	});
	s.tabel.replaceChildren(...isi);
}

function sibuk(page, ya) {
	page.uji.sibuk = ya;
	page.btn_primary?.prop("disabled", ya);
	page.btn_primary?.text(ya ? "Membaca…" : "Baca");
}

async function baca(page) {
	const s = page.uji;
	if (s.sibuk) return;
	galat(page, "");
	if (!s.gambar.length) return galat(page, "Pilih gambar dulu.");
	if (!s.pilih.size) return galat(page, "Centang minimal satu model.");
	clearInterval(s.jam);
	sibuk(page, true);
	try {
		const r = await panggil("uji", { gambar: JSON.stringify(s.gambar), model: JSON.stringify([...s.pilih]), tumpuk: s.tumpuk.checked ? 1 : 0 }, "POST");
		if (!r?.ok) {
			sibuk(page, false);
			return galat(page, r?.pesan || "Tidak berhasil.");
		}
		s.urutModel = [...s.pilih];
		s.uji = r.gambar;
		s.namaUji = [...s.nama];
		s.hasil = r.hasil || {};
		s.habis = false;
		const selesai = () => {
			clearInterval(s.jam);
			sibuk(page, false);
		};
		if (Object.keys(s.hasil).length === s.urutModel.length * s.uji.length) selesai(); // every model without a key
		tabel(page);
		const mulai = Date.now();
		const tanya = async () => {
			if (page.uji !== s) return clearInterval(s.jam);
			try {
				const h = await panggil("hasil", { id: r.id }, "GET");
				if (!h?.ok) {
					selesai();
					return galat(page, h?.pesan || "Hasil tidak bisa dimuat.");
				}
				s.hasil = h.hasil;
				if (h.selesai) selesai();
			} catch (t) {
				galat(page, t);
			}
			if (Date.now() - mulai > TUNGGU_DETIK * 1000) {
				s.habis = true;
				selesai();
			}
			tabel(page);
		};
		s.jam = setInterval(tanya, 2000);
	} catch (t) {
		sibuk(page, false);
		galat(page, t);
	}
}

frappe.pages["uji-model"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Uji Model", single_column: true });
	// no promise back: Frappe's set_action re-enables the button when it resolves, before the job's polling ends
	page.set_primary_action("Baca", () => {
		baca(page);
	});
	wrapper.uji_page = page;
	bangun(page);
};

frappe.pages["uji-model"].on_page_show = function (wrapper) {
	const page = wrapper.uji_page;
	panggil("daftar", {}, "GET").then((d) => model(page, d)).catch((t) => model(page, { ok: false, pesan: t }));
};
