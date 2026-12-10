// DO per tabung: fill `bpt_tabung` with the oldest Siap Kirim cylinders, as many as the TBG-3KG qty. With no TBG-3KG
// row yet the button asks how many and adds the row itself (demo 2026-12-09: "Isi dulu jumlah" left people stuck).
const TABUNG = "TBG-3KG";

async function isiTabung(frm, qty) {
	const { message } = await frappe.call("bpt.pengiriman.isi", { qty, company: frm.doc.company });
	frm.clear_table("bpt_tabung");
	(message || []).forEach((r) => frm.add_child("bpt_tabung", r));
	frm.refresh_field("bpt_tabung");
	if (message.length < qty) frappe.msgprint(`Hanya ${message.length} tabung Siap Kirim yang sudah masuk gudang.`);
}

frappe.ui.form.on("Delivery Note", {
	refresh(frm) {
		if (frm.doc.docstatus !== 0 || frm.doc.is_return) return;
		frm.add_custom_button("Isi tabung siap kirim", () => {
			const qty = (frm.doc.items || [])
				.filter((i) => i.item_code === TABUNG)
				.reduce((s, i) => s + (i.qty || 0), 0);
			if (qty) return isiTabung(frm, qty);
			frappe.prompt(
				{ fieldname: "jumlah", fieldtype: "Int", label: "Jumlah tabung yang dikirim", reqd: 1 },
				async ({ jumlah }) => {
					if (!(jumlah > 0)) return frappe.msgprint("Jumlah tabung harus lebih dari 0.");
					// reuse the empty row Desk adds to a new DO, else add one
					let r = (frm.doc.items || []).find((i) => !i.item_code) || frm.add_child("items");
					await frappe.model.set_value(r.doctype, r.name, "item_code", TABUNG);
					await frappe.model.set_value(r.doctype, r.name, "qty", jumlah);
					if (frm.doc.set_warehouse) await frappe.model.set_value(r.doctype, r.name, "warehouse", frm.doc.set_warehouse);
					frm.refresh_field("items");
					await isiTabung(frm, jumlah);
				},
				"Isi tabung siap kirim",
				"Isi",
			);
		});
	},
});
