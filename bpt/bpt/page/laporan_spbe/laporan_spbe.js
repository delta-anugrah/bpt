// Laporan SPBE (Abel 2026-11-30): the PERTA PAS scales' daily recap per SPBE, sample figures (bpt/spbe_laporan.py).
// One read, bpt.spbe_laporan.data; names reach the page through escape_html or textContent. Fiori look (Abel 2026-12-19):
// header card, filter bar, KPI tiles, chart and table cards (fiori_laporan.bundle.css). The filters are plain inputs in
// the page body: Frappe's page-head fields drew their placeholder over the select.
frappe.pages["laporan-spbe"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Laporan SPBE", single_column: true });
	const angka = (n, d = 0) => Number(n).toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });
	const esc = frappe.utils.escape_html;
	const body = $(`<div class="laporan-spbe fio-halaman">
		<div class="fio-kepala"><div><h2 class="fio-judul">Rekap timbangan SPBE</h2>
			<div class="fio-subjudul">Angka simulasi, belum dari timbangan SPBE. Tanpa ID tabung, timbangan hanya mencatat jumlah dan rata-rata.</div></div>
			<div class="fio-aksi"><span class="fio-status lembut kritis">DATA CONTOH</span></div></div>
		<div class="fio-filter">
			<label>Dari:<span class="ls-dari"></span></label>
			<label>Sampai:<span class="ls-sampai"></span></label>
			<label class="ls-label-spbe">SPBE:<select class="form-control input-sm ls-spbe"><option value="">Semua SPBE</option></select></label>
		</div>
		<div class="ls-kartu fio-ubin-baris"></div>
		<div class="fio-kartu ls-grafik-kartu" style="display:none"><div class="fio-toolbar"><h3 class="fio-toolbar-judul">Dimuat ke truk per hari</h3></div>
			<div class="ls-grafik"></div></div>
		<div class="fio-kartu"><div class="fio-toolbar"><h3 class="fio-toolbar-judul ls-judul-tabel">Rekap harian</h3><div class="fio-aksi ls-unduh"></div></div>
			<div class="ls-tabel fio-gulir"></div></div></div>`).appendTo(page.body);
	const dari = bpt.tanggal(body.find(".ls-dari"), { nama: "dari", label: "Dari", ubah: () => load() });
	const sampai = bpt.tanggal(body.find(".ls-sampai"), { nama: "sampai", label: "Sampai", ubah: () => load() });
	const spbe = body.find(".ls-spbe");
	spbe.on("change", () => load());
	let sibuk = false;
	bpt.unduh.pasang(body.find(".ls-unduh"), {
		laporan: () => "timbangan",
		saringan: () => ({ dari: dari.get_value(), sampai: sampai.get_value(), plant_floor: spbe.val() }),
	});

	function load() {
		if (sibuk) return;
		sibuk = true;
		frappe
			.xcall("bpt.spbe_laporan.data", { dari: dari.get_value() || null, sampai: sampai.get_value() || null, plant_floor: spbe.val() || null }, "GET")
			.then((d) => {
				// the server fixes a reversed or too long range: show the dates it used (`sibuk` keeps that from loading again)
				Promise.all([dari.set_value(d.dari), sampai.set_value(d.sampai)]).finally(() => (sibuk = false));
				const pilih = spbe.val();
				spbe.empty();
				// one SPBE: picked already, no "Semua SPBE" (Abel 2026-12-27)
				if (d.spbe.length !== 1) spbe.append('<option value="">Semua SPBE</option>');
				for (const s of d.spbe) spbe.append($("<option></option>").val(s.name).text(s.name));
				spbe.val(d.spbe.some((s) => s.name === pilih) ? pilih : d.spbe.length === 1 ? d.spbe[0].name : "");
				body.find(".ls-label-spbe").toggle(d.spbe.length > 1); // one SPBE: nothing to choose
				gambar(d);
			})
			.catch(() => (sibuk = false));
	}

	function gambar(d) {
		const b = d.baris;
		if (!b.length) {
			body.find(".ls-kartu").empty();
			body.find(".ls-grafik-kartu").hide();
			body.find(".ls-judul-tabel").text("Rekap harian");
			body.find(".ls-tabel").html('<div class="fio-kosong">Belum ada SPBE yang bisa Anda lihat.</div>');
			return;
		}
		const jumlah = (k) => b.reduce((n, r) => n + r[k], 0);
		const rata = (k) => b.reduce((n, r) => n + r[k] * r.ditimbang, 0) / jumlah("ditimbang");
		// [title, subtitle, value, unit, Fiori value state]
		const kartu = [
			["Ditimbang kosong", "Tabung", angka(jumlah("ditimbang")), "", ""],
			["Kosong < 4,95 kg", "Ke truk", angka(jumlah("tolak_kosong")), "", "kritis"],
			["Isi < 7,98 kg", "Diisi ulang", angka(jumlah("kurang_isi")), "", "kritis"],
			["Bocor", "Leak test", angka(jumlah("bocor")), "", "negatif"],
			["Dimuat ke truk", "Tabung", angka(jumlah("dimuat")), "", "positif"],
			["Rata-rata gas", "Per tabung", angka(rata("rata_gas"), 2), "kg", ""],
		];
		body.find(".ls-kartu").html(kartu.map(([j, s, v, u, w]) => `<div class="fio-ubin"><div><div class="fio-ubin-judul">${j}</div>
			<div class="fio-ubin-sub">${s}</div></div><div class="fio-ubin-angka ${w}">${v}${u ? `<small>${u}</small>` : ""}</div></div>`).join(""));
		// loaded per day, one line per SPBE
		const tanggal = [...new Set(b.map((r) => r.tanggal))];
		const nama = [...new Set(b.map((r) => r.plant_floor))];
		body.find(".ls-grafik-kartu").show();
		body.find(".ls-grafik").empty();
		new frappe.Chart(body.find(".ls-grafik")[0], {
			type: "line",
			height: 240,
			colors: ["#0070f2", "#256f3a", "#b44f00", "#aa0808", "#556b82"],
			data: {
				labels: tanggal.map((t) => frappe.datetime.str_to_user(t)),
				datasets: nama.map((n) => ({ name: n, values: tanggal.map((t) => b.find((r) => r.tanggal === t && r.plant_floor === n)?.dimuat || 0) })),
			},
			axisOptions: { xIsSeries: 1 },
		});
		const kolom = [
			["Tanggal"], ["SPBE"], ["Ditimbang kosong", "ditimbang"], ["Kosong < 4,95 kg", "tolak_kosong"], ["Diisi", "diisi"],
			["Isi < 7,98 kg (diisi ulang)", "kurang_isi"], ["Bocor", "bocor"], ["Dimuat", "dimuat"],
			["Rata-rata kosong (kg)", "rata_kosong", 2], ["Rata-rata isi (kg)", "rata_isi", 2], ["Rata-rata gas (kg)", "rata_gas", 2],
		];
		const baris = [...b].reverse().map((r) => `<tr><td class="text-nowrap">${frappe.datetime.str_to_user(r.tanggal)}</td><td class="fio-utama">${esc(r.plant_floor)}</td>${kolom
			.slice(2).map(([, k, d]) => `<td class="fio-angka">${angka(r[k], d || 0)}</td>`).join("")}</tr>`);
		body.find(".ls-judul-tabel").text(`Rekap harian (${b.length})`);
		body.find(".ls-tabel").html(`<table class="fio-tabel"><thead><tr>${kolom
			.map(([l], i) => `<th${i > 1 ? ' class="fio-angka"' : ""}>${l}</th>`).join("")}</tr></thead><tbody>${baris.join("")}</tbody></table>`);
	}

	load();
};
