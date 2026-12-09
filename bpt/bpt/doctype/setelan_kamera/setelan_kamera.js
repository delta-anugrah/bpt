// Setelan Kamera (bpt/baca_manual.py, Developer menu, Abel 2026-11-19): the status box and two buttons. Every value
// goes in through textContent; a failed call is a line in the box or an alert, never a dialog (Jesse 2026-10-21).
const SM = "bpt.baca_manual.";

function baris(isi, label, nilai, warna) {
	const p = document.createElement("div");
	p.style.margin = "4px 0";
	const b = document.createElement("b");
	b.textContent = label + ": ";
	const s = document.createElement("span");
	s.textContent = nilai;
	if (warna) s.style.color = warna;
	p.append(b, s);
	isi.append(p);
}

function kenapa_mati(st) {
	const kurang = [];
	if (!st.token) kurang.push("token bot belum diisi (Developer > Kunci API)");
	if (!st.grup) kurang.push("ID grup belum diisi");
	if (!st.rahasia) kurang.push("webhook belum dipasang");
	if (st.terpasang && !st.aktif) kurang.push("dimatikan di form ini");
	return kurang.join(", ");
}

function tampil(frm, st) {
	const wadah = frm.fields_dict.status_html.$wrapper.get(0);
	wadah.replaceChildren();
	if (!st) {
		baris(wadah, "Status", "Status belum bisa dimuat.", "var(--red-600)");
		return;
	}
	if (st.mode === false) {
		baris(wadah, "Status", "Fitur ini tidak dipakai di mode server ini.", "var(--orange-600)");
		return;
	}
	baris(wadah, "Fitur", st.aktif ? "Aktif" : "Mati: " + kenapa_mati(st), st.aktif ? "var(--green-600)" : "var(--orange-600)");
	baris(wadah, "Model", st.model + " (" + st.penyedia + ")");
	baris(wadah, "Kunci " + st.penyedia, st.kunci ? "Terisi" : "Belum diisi (Developer > Kunci API): semua bacaan ragu langsung ke grup");
	if (st.token) {
		baris(wadah, "Bot", st.bot ? "@" + st.bot : "Tidak tersambung (" + (st.tg_galat || "galat") + ")", st.bot ? null : "var(--red-600)");
		const w = st.webhook;
		baris(
			wadah,
			"Webhook",
			!w ? "-" : !w.host ? "Belum dipasang" : w.host + (w.galat ? " (galat terakhir: " + w.galat + ")" : " (normal)"),
		);
	}
	baris(
		wadah,
		"Hari ini",
		st.claude_hari_ini + " panggilan model, biaya US$ " + (st.biaya_usd || 0).toFixed(4),
	);
	baris(wadah, "Menunggu jawaban", String(st.menunggu));
	const cat = document.createElement("div");
	cat.className = "text-muted small";
	cat.style.marginTop = "8px";
	cat.textContent = "Token bot, kunci Claude dan kunci OpenRouter diganti di Developer > Kunci API.";
	wadah.append(cat);
}

function muat(frm) {
	const wadah = frm.fields_dict.status_html.$wrapper.get(0);
	if (!wadah.childElementCount) {
		// the P mark until the status is in (Abel 2026-11-19); a refresh keeps the old status meanwhile
		const m = document.createElement("div");
		m.className = "bpt-memuat";
		m.textContent = "Memuat…";
		wadah.replaceChildren(m);
	}
	frappe.call({
		method: SM + "status",
		type: "GET",
		freeze: false,
		callback: (r) => tampil(frm, r.message),
		error: () => tampil(frm, null),
	});
}

function tombol(frm, label, metode) {
	frm.add_custom_button(label, () => {
		frappe.call({
			method: SM + metode,
			type: "POST",
			callback: (r) => {
				const h = r.message || {};
				// show_alert writes HTML
				frappe.show_alert({ message: frappe.utils.escape_html(h.pesan || "Gagal."), indicator: h.ok ? "green" : "orange" }, 7);
				muat(frm);
			},
			error: () => frappe.show_alert({ message: "Gagal menghubungi server.", indicator: "orange" }, 7),
		});
	});
}

frappe.ui.form.on("Setelan Kamera", {
	refresh(frm) {
		// Frappe's ControlData skips the placeholder on a Single DocType (set_input_attributes returns before it): the
		// defaults (Abel 2026-11-19) are put on here
		for (const f of Object.values(frm.fields_dict)) {
			if (f.df.placeholder && f.$input && f.df.fieldtype !== "Select") f.$input.attr("placeholder", f.df.placeholder);
		}
		if (["tunggal", "sumber", undefined, null, ""].includes(frappe.boot.bpt_mode)) {  // unset is tunggal
			tombol(frm, "Tes kirim ke grup", "tes_kirim");
			tombol(frm, "Pasang webhook", "pasang");
		}
		// a sample NG read through Claude, then the group (Abel 2026-12-09): the demo path, mode tunggal only
		if (["tunggal", undefined, null, ""].includes(frappe.boot.bpt_mode)) tombol(frm, "Simulasi salah baca", "simulasi");
		muat(frm);
	},
});
