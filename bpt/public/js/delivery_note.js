// DO per tabung: fill `bpt_tabung` with the oldest Siap Kirim cylinders, as many as the TBG-3KG qty.
frappe.ui.form.on("Delivery Note", {
	refresh(frm) {
		if (frm.doc.docstatus !== 0 || frm.doc.is_return) return;
		frm.add_custom_button("Isi tabung siap kirim", async () => {
			const qty = (frm.doc.items || [])
				.filter((i) => i.item_code === "TBG-3KG")
				.reduce((s, i) => s + (i.qty || 0), 0);
			if (!qty) {
				frappe.msgprint("Isi dulu jumlah TBG-3KG di daftar barang.");
				return;
			}
			const { message } = await frappe.call("bpt.pengiriman.isi", { qty, company: frm.doc.company });
			frm.clear_table("bpt_tabung");
			(message || []).forEach((r) => frm.add_child("bpt_tabung", r));
			frm.refresh_field("bpt_tabung");
			if (message.length < qty) frappe.msgprint(`Hanya ${message.length} tabung Siap Kirim yang sudah masuk gudang.`);
		});
	},
});
