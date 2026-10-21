// One gudang: stock only comes in or goes out, never moves between gudang. The other entry types open Work Order,
// BOM and Supplier fields (bpt/blokir.py).
// On refresh, after ERPNext's controller sets its own stock_entry_type query on load.
frappe.ui.form.on("Stock Entry", {
	refresh(frm) {
		frm.set_query("stock_entry_type", () => ({
			filters: { name: ["in", ["Material Receipt", "Material Issue"]] },
		}));
	},
});
