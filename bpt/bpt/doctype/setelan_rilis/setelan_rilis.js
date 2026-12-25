// Setelan Rilis (System Manager, by the search only since 2026-12-26: the Lokasi page's Rilis PC SPBE tab sets it; bpt/rilis.py): read only as a form; its buttons call bpt.rilis,
// which checks, rate limits and audits every change. Cloud only (mode sumber): elsewhere the buttons are not drawn.
// No error dialog: a refusal shows as an alert.
frappe.ui.form.on("Setelan Rilis", {
	refresh(frm) {
		frm.disable_save();
		if (frappe.boot.bpt_mode !== "sumber") return;
		const panggil = (metode, args, pesan) =>
			frappe.call({
				method: `bpt.rilis.${metode}`,
				type: "POST",
				args,
				silent: true,
				callback: () => {
					frappe.show_alert({ message: pesan, indicator: "green" });
					frm.reload_doc();
				},
				error: (r) => {
					let teks = "Tidak berhasil. Coba lagi.";
					try {
						const m = JSON.parse(JSON.parse(r?._server_messages || "[]")[0] || "{}").message;
						if (m) teks = frappe.utils.html2text(m);
					} catch (e) {}
					frappe.show_alert({ message: teks, indicator: "red" }, 8);
				},
			});
		frm.add_custom_button("Ubah jendela", () => {
			const d = new frappe.ui.Dialog({
				title: "Jendela pembaruan otomatis (WIB)",
				fields: [
					{ fieldname: "mulai", label: "Mulai (HH:MM)", fieldtype: "Data", reqd: 1, default: frm.doc.jendela_mulai || "02:00" },
					{ fieldname: "selesai", label: "Selesai (HH:MM)", fieldtype: "Data", reqd: 1, default: frm.doc.jendela_selesai || "04:45" },
					{
						fieldname: "ket",
						fieldtype: "HTML",
						options: '<div class="text-muted small">Minimal 30 menit, maksimal 23 jam. Selesai lebih awal dari mulai berarti lewat tengah malam.</div>',
					},
				],
				primary_action_label: "Simpan",
				primary_action(v) {
					d.hide();
					panggil("setelan", { mulai: v.mulai, selesai: v.selesai }, "Jendela disimpan.");
				},
			});
			d.show();
		});
		const jeda = !!frm.doc.jeda;
		frm.add_custom_button(jeda ? "Lanjutkan pembaruan" : "Jeda semua pembaruan", () =>
			frappe.confirm(
				jeda ? "Lanjutkan pembaruan PC?" : "Jeda semua pembaruan PC? PC yang sedang memasang tetap menyelesaikan atau mengembalikan.",
				() => panggil("jeda", { aktif: jeda ? 0 : 1 }, jeda ? "Pembaruan dilanjutkan." : "Pembaruan dijeda.")
			)
		);
	},
});
