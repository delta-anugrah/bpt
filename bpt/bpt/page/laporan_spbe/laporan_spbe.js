// Laporan SPBE (Abel 2026-11-30): the PERTA PAS scales' daily recap per SPBE, sample figures (bpt/spbe_laporan.py).
// One read, bpt.spbe_laporan.data; names reach the page through escape_html.
frappe.pages["laporan-spbe"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({ parent: wrapper, title: "Laporan SPBE", single_column: true });
	const angka = (n, d = 0) => Number(n).toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });
	const esc = frappe.utils.escape_html;
	const isi = () => load();
	const dari = page.add_field({ fieldname: "dari", label: "Dari", fieldtype: "Date", change: isi });
	const sampai = page.add_field({ fieldname: "sampai", label: "Sampai", fieldtype: "Date", change: isi });
	const spbe = page.add_field({ fieldname: "spbe", label: "SPBE", fieldtype: "Select", options: [""], change: isi });
	const body = $(`<div class="laporan-spbe">
		<div class="text-muted small mb-3"><span class="indicator-pill orange">DATA CONTOH</span>
		Angka simulasi, belum dari timbangan SPBE. Tanpa ID tabung, timbangan hanya mencatat jumlah dan rata-rata.</div>
		<div class="ls-kartu row"></div><div class="ls-grafik"></div><div class="ls-tabel table-responsive"></div></div>`).appendTo(page.body);
	let sibuk = false;

	function load() {
		if (sibuk) return;
		sibuk = true;
		frappe
			.xcall("bpt.spbe_laporan.data", { dari: dari.get_value() || null, sampai: sampai.get_value() || null, plant_floor: spbe.get_value() || null }, "GET")
			.then((d) => {
				sibuk = false;
				// the server fixes a reversed or too long range: show the dates it used (the same value fires no change)
				if (dari.get_value() !== d.dari) dari.set_value(d.dari);
				if (sampai.get_value() !== d.sampai) sampai.set_value(d.sampai);
				const pilih = spbe.get_value();
				spbe.df.options = ["", ...d.spbe.map((s) => s.name)];
				spbe.refresh();
				spbe.set_input(pilih || "");
				gambar(d);
			})
			.catch(() => (sibuk = false));
	}

	function gambar(d) {
		const b = d.baris;
		if (!b.length) {
			body.find(".ls-kartu, .ls-grafik").empty();
			body.find(".ls-tabel").html('<p class="text-muted">Belum ada SPBE yang bisa Anda lihat.</p>');
			return;
		}
		const jumlah = (k) => b.reduce((n, r) => n + r[k], 0);
		const rata = (k) => b.reduce((n, r) => n + r[k] * r.ditimbang, 0) / jumlah("ditimbang");
		const kartu = [
			["Ditimbang kosong", angka(jumlah("ditimbang"))],
			["Kosong < 4,95 kg (ke truk)", angka(jumlah("tolak_kosong"))],
			["Isi < 7,98 kg (diisi ulang)", angka(jumlah("kurang_isi"))],
			["Bocor (leak test)", angka(jumlah("bocor"))],
			["Dimuat ke truk", angka(jumlah("dimuat"))],
			["Rata-rata gas", angka(rata("rata_gas"), 2) + " kg"],
		];
		body.find(".ls-kartu").html(kartu.map(([l, v]) => `<div class="col-6 col-md-2 mb-3"><div class="frappe-card p-3">
			<div class="text-muted small">${l}</div><div class="h4 mb-0">${v}</div></div></div>`).join(""));
		// loaded per day, one line per SPBE
		const tanggal = [...new Set(b.map((r) => r.tanggal))];
		const nama = [...new Set(b.map((r) => r.plant_floor))];
		body.find(".ls-grafik").empty();
		new frappe.Chart(body.find(".ls-grafik")[0], {
			title: "Dimuat ke truk per hari",
			type: "line",
			height: 240,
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
		const baris = [...b].reverse().map((r) => `<tr><td class="text-nowrap">${frappe.datetime.str_to_user(r.tanggal)}</td><td>${esc(r.plant_floor)}</td>${kolom
			.slice(2).map(([, k, d]) => `<td class="text-right">${angka(r[k], d || 0)}</td>`).join("")}</tr>`);
		body.find(".ls-tabel").html(`<table class="table table-bordered table-sm"><thead><tr>${kolom
			.map(([l], i) => `<th${i > 1 ? ' class="text-right"' : ""}>${l}</th>`).join("")}</tr></thead><tbody>${baris.join("")}</tbody></table>`);
	}

	load();
};
