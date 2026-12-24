// "Unduh" (Excel / PDF) on the screens (Abel 2026-12-23): bpt.unduh.pasang(place, opsi) adds the button, which asks
// bpt.unduh.buat for the screen's report under its current filters; the server reads the rows and lays it out
// (bpt/laporan_layar.py). A failure is a toast, never a dialog (no error dialog on a kept screen).
// bpt.unduh.laporan(report, name) adds the same button to a script report.
frappe.provide("bpt.unduh");

/** opsi: laporan() the report's name, saringan() its filters, tanya() optional: more filters asked first (null: cancelled). */
async function kirim(opsi, format) {
	const lagi = opsi.tanya ? await opsi.tanya() : {};
	if (!lagi) return;
	const isi = new URLSearchParams({ laporan: opsi.laporan(), saringan: JSON.stringify({ ...opsi.saringan(), ...lagi }), format });
	const r = await fetch("/api/method/bpt.unduh.buat", {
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

/** A period asked before the download; resolves to {dari, sampai}, or null when closed. */
bpt.unduh.tanya_periode = (dari, sampai) =>
	new Promise((selesai) => {
		const dlg = new frappe.ui.Dialog({
			title: "Periode laporan",
			fields: [
				{ fieldtype: "Date", fieldname: "dari", label: "Dari", reqd: 1, default: dari },
				{ fieldtype: "Column Break" },
				{ fieldtype: "Date", fieldname: "sampai", label: "Sampai", reqd: 1, default: sampai },
			],
			primary_action_label: "Unduh",
			primary_action: (v) => {
				selesai(v);
				dlg.hide();
			},
		});
		dlg.onhide = () => selesai(null); // after an answer this changes nothing
		dlg.show();
	});

/** A script report's visible "Unduh" group; `nama` is its laporan_layar name. */
bpt.unduh.laporan = function (report, nama) {
	if (!frappe.boot.bpt_unduh || report.__bpt_unduh) return;
	report.__bpt_unduh = true;
	const opsi = { laporan: () => nama, saringan: () => report.get_filter_values() || {} };
	for (const [label, format] of [["Excel", "xlsx"], ["PDF", "pdf"]])
		report.page.add_inner_button(label, () => {
			frappe.show_alert({ message: "Menyiapkan laporan…", indicator: "blue" });
			kirim(opsi, format).catch(() => frappe.show_alert({ message: "Gagal membuat berkas. Coba lagi.", indicator: "red" }));
		}, "Unduh");
};
