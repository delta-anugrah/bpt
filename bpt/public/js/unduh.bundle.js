// "Unduh" (Excel / PDF) on the screens' tables (Abel 2026-12-23): bpt.unduh.pasang(place, opsi) adds the button,
// which reads the table as drawn (after the page's filters and search) and posts it to bpt.unduh.tabel. A failure is
// a toast, never a dialog (no error dialog on a kept screen). bpt.unduh.laporan(report) adds the same button to a
// script report, wired to Frappe's own Export and PDF.
frappe.provide("bpt.unduh");

const SEL_ABAI = "button, .btn, .fio-tombol, input, select, textarea, svg, .sr-only";

/** One cell as text: buttons and inputs left out, line breaks as " · ". */
function teks(el) {
	const c = el.cloneNode(true);
	c.querySelectorAll(SEL_ABAI).forEach((x) => x.remove());
	c.style.cssText = "position:absolute;left:-99999px;top:0;white-space:normal";
	document.body.appendChild(c);
	const t = c.innerText;
	c.remove();
	return t.split(/\n+/).map((s) => s.trim()).filter(Boolean).join(" · ");
}

/** "1.234,56" -> 1234.56; a unit or any other text ("8.000 kg · 120 tabung") stays text. */
function angka(s) {
	if (!/^-?(\d{1,3}(\.\d{3})+|\d+)(,\d+)?$/.test(s)) return s || null;
	return Number(s.replace(/\./g, "").replace(",", "."));
}

/** {kolom, angka, baris} of a table: columns with no header (action buttons) are left out, so are placeholder rows. */
bpt.unduh.baca = function (tabel) {
	const th = [...tabel.querySelectorAll("thead th")];
	const pakai = th.map((h) => teks(h) !== "");
	const kolom = th.map(teks).filter((_, i) => pakai[i]);
	const isAngka = th.map((h) => h.classList.contains("fio-angka")).filter((_, i) => pakai[i]);
	const baris = [];
	for (const tr of tabel.querySelectorAll("tbody tr")) {
		const td = [...tr.children].filter((c) => c.tagName === "TD");
		if (td.length !== th.length || tr.offsetParent === null) continue; // "Memuat…", an empty state, a hidden row
		const r = td.filter((_, i) => pakai[i]).map(teks);
		baris.push(r.map((v, j) => (isAngka[j] ? angka(v) : v || null)));
	}
	return { kolom, angka: isAngka, baris };
};

async function kirim(opsi, format) {
	if (opsi.siapkan) await opsi.siapkan();
	const tabel = opsi.tabel();
	if (!tabel) return frappe.show_alert({ message: "Belum ada tabel untuk diunduh.", indicator: "orange" });
	const t = bpt.unduh.baca(tabel);
	if (!t.baris.length) return frappe.show_alert({ message: "Tabel kosong, tidak ada yang diunduh.", indicator: "orange" });
	const isi = new URLSearchParams({
		judul: opsi.judul(),
		kolom: JSON.stringify(t.kolom),
		angka: JSON.stringify(t.angka),
		baris: JSON.stringify(t.baris),
		format,
		keterangan: opsi.keterangan ? opsi.keterangan() : "",
		jenis: opsi.jenis || "spbe",
		contoh: opsi.contoh ? 1 : 0,
	});
	const r = await fetch("/api/method/bpt.unduh.tabel", {
		method: "POST",
		headers: { "X-Frappe-CSRF-Token": frappe.csrf_token, Accept: "application/json" },
		body: isi,
	});
	if (!r.ok) {
		let pesan = "Gagal membuat berkas. Coba lagi.";
		try {
			const j = await r.json();
			const m = j._server_messages && JSON.parse(JSON.parse(j._server_messages)[0]).message;
			// an inert document: no script or image runs while the message becomes plain text
			if (m) pesan = new DOMParser().parseFromString(String(m), "text/html").body.textContent;
		} catch (e) {
			// keep the generic text
		}
		return frappe.show_alert({ message: frappe.utils.escape_html(pesan), indicator: "red" });
	}
	const nama = /filename="?([^";]+)/.exec(r.headers.get("Content-Disposition") || "")?.[1] || `laporan.${format}`;
	const a = document.createElement("a");
	a.href = URL.createObjectURL(await r.blob());
	a.download = nama;
	document.body.appendChild(a);
	a.click();
	setTimeout(() => (URL.revokeObjectURL(a.href), a.remove()), 1000);
}

/** The button: one "Unduh" with Excel and PDF in its menu, appended to `tempat`. */
bpt.unduh.pasang = function (tempat, opsi) {
	if (!frappe.boot.bpt_unduh) return null; // Setelan Akses `unduh` off: no button (the server refuses too)
	const el = $(`<div class="dropdown bpt-unduh">
		<button type="button" class="fio-tombol dropdown-toggle" data-toggle="dropdown" aria-haspopup="true" aria-expanded="false">Unduh</button>
		<div class="dropdown-menu dropdown-menu-right">
			<button type="button" class="dropdown-item" data-format="xlsx">Excel (.xlsx)</button>
			<button type="button" class="dropdown-item" data-format="pdf">PDF</button>
		</div></div>`).appendTo(tempat);
	el.find("[data-format]").on("click", function () {
		const tombol = el.find(".dropdown-toggle").prop("disabled", true).text("Menyiapkan…");
		kirim(opsi, this.dataset.format)
			.catch(() => frappe.show_alert({ message: "Gagal membuat berkas. Coba lagi.", indicator: "red" }))
			.finally(() => tombol.prop("disabled", false).text("Unduh"));
	});
	return el;
};

/** A script report's visible "Unduh" group: Frappe's own Export (Excel) and PDF, the same as its menu. */
bpt.unduh.laporan = function (report) {
	if (!frappe.boot.bpt_unduh || report.__bpt_unduh) return;
	report.__bpt_unduh = true;
	// Frappe's own export and PDF fail with a JS error while the table is still loading or empty
	const siap = (f) => () =>
		report.datatable && report.data?.length ? f() : frappe.show_alert({ message: "Laporan belum siap atau kosong.", indicator: "orange" });
	report.page.add_inner_button("Excel", siap(() => report.export_report()), "Unduh");
	report.page.add_inner_button(
		"PDF",
		siap(() => {
			const d = frappe.ui.get_print_settings(false, (s) => report.pdf_report(s), report.report_doc.letter_head,
				report.get_visible_columns(), true, "PDF");
			report.add_portrait_warning && report.add_portrait_warning(d);
		}),
		"Unduh"
	);
};
