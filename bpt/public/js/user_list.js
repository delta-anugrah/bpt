// The User list's Peran BPT, Perusahaan / MOR and Paket columns (Abel 2026-12-09), read live from bpt.pengguna.daftar
// after each load: their fields are never stored. Extends Frappe's own settings (core user_list.js loads first).
(() => {
	const ringkas = {};
	const isi = (kunci) => (value, df, doc) => {
		const r = ringkas[doc.name];
		if (r && !r[kunci]) return bpt.warna.kosong(); // answered, nothing to show
		return `<span class="ellipsis">${r ? frappe.utils.escape_html(r[kunci]) : ""}</span>`;
	};
	const s = (frappe.listview_settings["User"] = frappe.listview_settings["User"] || {});
	s.formatters = Object.assign(s.formatters || {}, {
		// one pill per role, coloured by side (bpt.warna, Abel 2026-12-14); blank until bpt.pengguna.daftar answers
		bpt_kolom_peran: (value, df, doc) => (ringkas[doc.name] ? bpt.warna.pil_banyak(ringkas[doc.name].peran) : ""),
		bpt_kolom_pt: isi("pt"),
		bpt_kolom_paket: isi("paket"),
	});
	const lama = s.refresh;
	s.refresh = function (listview) {
		lama && lama.call(this, listview);
		if (!frappe.user.has_role("System Manager")) return;
		// every load asks again (render_list doesn't fire refresh), so a changed role shows on the next refresh
		const baru = (listview.data || []).map((d) => d.name);
		if (!baru.length) return;
		frappe.xcall("bpt.pengguna.daftar", { users: baru }).then((r) => {
			baru.forEach((n) => (ringkas[n] = (r || {})[n] || {}));
			listview.render_list();
		});
	};
})();
