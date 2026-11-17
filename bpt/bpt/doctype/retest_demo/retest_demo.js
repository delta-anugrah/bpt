// Retest Demo (bpt/retest_demo.py): only sample BPTs can be picked. Not bpt_nonaktif here: it is permlevel 1, and a
// filter on it makes Frappe refuse the whole link search (empty list); the server refuses a deactivated BPT on save
frappe.ui.form.on("Retest Demo", {
	setup(frm) {
		frm.set_query("plant_floor", () => ({
			filters: { bpt_data_contoh: 1, bpt_kode: ["is", "set"], bpt_jenis: "BPT" },
		}));
	},
});
