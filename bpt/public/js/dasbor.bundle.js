// Dasbor Proses (Laporan): the retest processes in charts, from bpt.dasbor.data. The server sends the cards and every chart
// ({bagian, judul, keterangan, ...frappe-charts options}); this draws them under their section headings, in order. A new
// chart is a new function in bpt/dasbor.py's GRAFIK, nothing here.
frappe.provide("bpt.dasbor");

const CSS = `
.bpt-dasbor{padding:0 15px 24px}
.bpt-dasbor .kartu{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px;margin:4px 0 8px}
.bpt-dasbor .kartu>div,.bpt-dasbor .grafik{background:var(--card-bg);border:1px solid var(--border-color);
	border-radius:var(--border-radius-lg);box-shadow:var(--shadow-sm);padding:12px 16px;min-width:0}
/* rows of 5 (Abel 2026-12-08): every label keeps two lines' height, so every figure sits on the same line */
.bpt-dasbor .kartu .l{color:var(--text-muted);font-size:var(--text-sm);line-height:1.4;min-height:2.8em;
	display:flex;align-items:flex-start;gap:6px}
.bpt-dasbor .kartu .l i{width:8px;height:8px;border-radius:50%;flex:none;margin-top:.45em}
.bpt-dasbor .kartu .v{font-size:var(--text-xl);font-weight:600;margin-top:4px;color:var(--heading-color);
	white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
@media (max-width:1199px){.bpt-dasbor .kartu{grid-template-columns:repeat(3,minmax(0,1fr))}}
@media (max-width:575px){.bpt-dasbor .kartu{grid-template-columns:repeat(2,minmax(0,1fr))}}
.bpt-dasbor h4{font-size:var(--text-lg);font-weight:600;margin:24px 0 10px;color:var(--heading-color)}
.bpt-dasbor .kisi{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.bpt-dasbor .kisi>.grafik:last-child:nth-child(odd){grid-column:1/-1}
.bpt-dasbor .grafik .j{font-weight:600;color:var(--heading-color)}
.bpt-dasbor .grafik .k{color:var(--text-muted);font-size:var(--text-sm)}
.bpt-dasbor .pesan{color:var(--text-muted);padding:40px 0;text-align:center}
.bpt-dasbor.memuat{opacity:.5;pointer-events:none}
@media (max-width:767px){.bpt-dasbor .kisi{grid-template-columns:minmax(0,1fr)}}`;
const WARNA = { Blue: "var(--blue-500)", Red: "var(--red-500)", Green: "var(--green-500)", Grey: "var(--gray-500)" };
const esc = (s) => frappe.utils.escape_html(String(s ?? ""));

bpt.dasbor.pasang = function (page) {
	if (!document.getElementById("bpt-dasbor-css"))
		$(`<style id="bpt-dasbor-css">${CSS}</style>`).appendTo(document.head);
	const isi = $('<div class="bpt-dasbor"><div class="pesan bpt-memuat">Memuat…</div></div>').appendTo(page.main);
	let diam = true; // while the first load sets the filters, their change doesn't load again
	let giliran = 0; // only the newest answer is drawn
	const segarkan = frappe.utils.debounce(() => muat(), 300);
	const ubah = () => !diam && segarkan();
	const f = {
		from_date: page.add_field({ fieldname: "from_date", label: "Dari Tanggal", fieldtype: "Date", change: ubah }),
		to_date: page.add_field({ fieldname: "to_date", label: "Sampai Tanggal", fieldtype: "Date", change: ubah }),
		// BPTs only: an owner of a BPT and an SPBE reads both sites (an SPBE typed in gives the empty state)
		plant_floor: page.add_field({
			fieldname: "plant_floor", label: "BPT", fieldtype: "Link", options: "Plant Floor", change: ubah,
			get_query: () => ({ filters: { bpt_jenis: "BPT" } }),
		}),
	};

	async function muat(awal) {
		const nomor = ++giliran;
		isi.addClass("memuat");
		const arg = awal ? {} : Object.fromEntries(Object.entries(f).map(([k, c]) => [k, c.get_value() || undefined]));
		let d;
		try {
			d = await frappe.xcall("bpt.dasbor.data", arg, "GET");
		} finally {
			if (nomor === giliran) isi.removeClass("memuat");
		}
		if (nomor !== giliran) return;
		if (awal) {
			// the server's default range: the last 7 days with retests
			await f.from_date.set_value(d.from_date);
			await f.to_date.set_value(d.to_date);
			diam = false;
		}
		gambar(d);
	}

	function gambar(d) {
		isi.empty();
		$(`<div class="kartu">${d.kartu
			.map((k) => `<div><div class="l"><i style="background:${WARNA[k.indicator] || WARNA.Grey}"></i>${esc(k.label)}</div>
				<div class="v">${esc(k.value)}</div></div>`)
			.join("")}</div>`).appendTo(isi);
		if (!d.ada) {  // no retests in the range: three charts have fixed labels, so their labels say nothing
			$('<div class="pesan">Tidak ada retest pada rentang tanggal ini.</div>').appendTo(isi);
			return;
		}
		let kisi, bagian;
		for (const { bagian: b, judul, keterangan, ...opsi } of d.grafik) {
			if (b !== bagian) {
				bagian = b;
				$(`<h4>${esc(b)}</h4>`).appendTo(isi);
				kisi = $('<div class="kisi"></div>').appendTo(isi);
			}
			const kotak = $(`<div class="grafik"><div class="j">${esc(judul)}</div><div class="k">${esc(keterangan)}</div>
				<div class="c"></div></div>`).appendTo(kisi);
			// seriesLabelSpaceRatio: frappe-charts gives a label 60 % of its slot (7 px a letter) and cut "Pengembangan"
			new frappe.Chart(kotak.find(".c")[0], {
				height: 240,
				...opsi,
				axisOptions: { xIsSeries: 0, seriesLabelSpaceRatio: 1, ...opsi.axisOptions },
			});
		}
	}

	muat(true);
	return { muat };
};
