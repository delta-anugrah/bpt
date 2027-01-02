// One gate event in words and in a dialog, shared by Kejadian Gate and Pantau SPBE (bpt/kejadian.py `rinci`). Values reach
// the page through textContent or escape_html.
import { BUKAN, HOLD, foto, kata, pasangan, status, teks, WARNA_BUKA, WARNA_PROSES } from "./gate_spbe.js";

const esc = (s) => frappe.utils.escape_html(String(s ?? ""));
export const waktu = (s) => (s ? frappe.datetime.str_to_user(s) : "");
export const baca = (method, args) =>
	new Promise((ok, gagal) => frappe.call({ method: `bpt.kejadian.${method}`, type: "GET", args, silent: true, callback: (r) => ok(r.message), error: gagal }));

/** What an event says, in one line of text. A code this page does not know shows its data as it came, and so does a value
 * of an odd type: one strange event never blanks a list. */
export function keterangan(b, l) {
	const d = b.data || {};
	const jalur = () => [d.lanes].flat().map(teks).filter(Boolean).join(", ");
	const sampai = () => (b.until ? `sampai ${waktu(b.until)}` : "belum tersambung lagi");
	const isi = {
		PASSAGE: () => [kata(l.process, b.process), kata(l.opened_by, b.opened_by), kata(l.reason, b.reason)],
		TAG: () => [d.tag && `tag berakhiran ${teks(d.tag)}`, !b.plate && "tidak terdaftar", jalur()],
		PLATE: () => [kata(l.by, d.by)],
		FACE: () => [kata(l.face, d.result)],
		LOOP: () => [jalur()],
		BARRIER: () => [kata(l.action, d.action), kata(l.which, d.which), kata(l.why, d.why), kata(l.result, d.result)],
		HOLD: () => [kata(HOLD, d.hold)],
		TAILGATE: () => [],
		DEVICE: () => {
			const [jenis, ...kode] = teks(d.device).split(":");
			return [[kata(l.device, jenis), kode.join(":")].filter(Boolean).join(" "), sampai()];
		},
		SYSTEM: () => [kata(l.what, d.what), d.what === "EDGE_GAP" ? sampai() : teks(d.count)],
	};
	try {
		if (Object.hasOwn(isi, b.code)) return isi[b.code]().filter(Boolean).join(", ");
	} catch (e) {
		console.warn(e);
	}
	return JSON.stringify(d);
}

const lencana = (isi, tanda) => $("<span></span>").append(document.createTextNode(`${isi} `), tanda.map((t) => [status(t, "info"), " "]).flat())[0];

/** Where an event's plate comes from: the truck of the RFID tag, the camera, or both when they say the same. */
function sumber(k) {
	const d = k.data || {};
	const tag = k.code === "TAG" || d.by === "tag" || d.plate_by === "tag" || !k.plate || k.plate === k.tag_plate;
	return [tag && "dari RFID", (d.plate_by === "camera" || d.by === "local") && "dari kamera"].filter(Boolean);
}

/** What the plate camera alone read. `k.pembaca` (which model) comes to a developer only. */
function kamera(k) {
	const d = k.data || {};
	const plat = teks(d.camera_plate) || (d.plate_by === "camera" ? k.plate : "");
	if (plat) return lencana(plat, k.pembaca ? [k.pembaca] : []);
	if (d.checking || k.photo_note === "WAITING") return "Masih dibaca";
	// a gate older than `camera_plate` does not say what the camera read beside the tag
	return "camera_plate" in d || k.photo_note === "NO_PLATE" || !k.plate ? "Tidak terbaca" : "Tidak tercatat";
}

/** One event in a dialog: its photos, its facts and what the gate saw around it. Closing gives the focus back to the
 * event's `data-id` in `isi`. */
export function bukaKejadian(id, isi) {
	const dlg = new frappe.ui.Dialog({ title: "Detail Kejadian", size: "large", fields: [{ fieldtype: "HTML", fieldname: "isi" }] });
	const kotak = $('<div class="kj-rinci bpt-dok-detail"><div class="bpt-memuat">Memuat…</div></div>').appendTo(dlg.fields_dict.isi.$wrapper.empty());
	dlg.onhide = () => {
		dlg.$wrapper.one("hidden.bs.modal", () => {
			dlg.$wrapper.remove();
			isi.find(`[data-id="${CSS.escape(id)}"]:visible`).first().trigger("focus"); // back where the keyboard was
		});
	};
	dlg.show();
	baca("rinci", { id }).then((d) => {
		const k = d.kejadian;
		if (!k) return kotak.empty().append($('<div class="fio-kosong"></div>').text("Kejadian ini sudah tidak ada."));
		const l = d.label;
		dlg.set_title(esc(kata(l.code, k.code)));
		kotak.empty();
		const boleh = Object.keys(d.foto).length > 0;
		const gambar = [["cctv", "Foto gate (CCTV)"], ["plat", "Foto plat"], ["kunjungan_masuk", "Kunjungan: masuk"], ["kunjungan_keluar", "Kunjungan: keluar"]]
			.map(([f, judul]) => [foto(d.foto[f], judul), judul]).filter(([a]) => a);
		if (gambar.length)
			$('<div class="kj-foto"></div>').append(gambar.map(([a, judul]) => $("<figure></figure>").append(a, $("<figcaption></figcaption>").text(judul)))).appendTo(kotak);
		const pesan = !boleh ? "Foto hanya untuk Pertamina" : kata(l.photo_note, k.photo_note) || (gambar.length || k.code !== "PASSAGE" ? "" : "Belum ada foto.");
		if (pesan) $('<p class="kj-petunjuk"></p>').text(pesan).appendTo(kotak);
		const lewat = k.code === "PASSAGE";
		const plat = k.plate || k.tag_plate;
		kotak.append(pasangan([
			["Waktu", waktu(k.at)],
			...(k.until ? [["Sampai", waktu(k.until)]] : []),
			...(lewat ? [
				["Proses", k.process && $(status([kata(l.process, k.process), kata(l.reason, k.reason)].filter(Boolean).join(": "), WARNA_PROSES[k.process]))[0]],
				["Palang dibuka", k.opened_by && $(status(kata(l.opened_by, k.opened_by), WARNA_BUKA[k.opened_by]))[0]],
				["Arah", kata(l.direction, k.direction)],
			] : [["Keterangan", keterangan(k, l)]]),
			["Plat", plat ? lencana(plat, sumber(k)) : lewat && !BUKAN.includes(k.process) ? "Tidak terbaca" : ""],
			...(k.tag_plate && k.tag_plate !== plat ? [["Plat dari tag RFID", k.tag_plate]] : []),
			...(k.code === "PASSAGE" && !BUKAN.includes(k.process) ? [["Kamera plat", kamera(k)]] : []),
			["Perusahaan", k.company_name],
			["Terdaftar", plat ? (k.vehicle_id ? "Truk terdaftar" : "Kendaraan lain") : ""],
			["Jalur", k.lane],
		]));
		$("<h4></h4>").text("Kejadian di sekitarnya").appendTo(kotak);
		if (!d.sekitar.length) $('<p class="kj-petunjuk"></p>').text("Tidak ada kejadian lain dalam 2 menit sebelum dan sesudahnya.").appendTo(kotak);
		else {
			const ul = $('<ul class="kj-sekitar"></ul>').appendTo(kotak);
			for (const x of d.sekitar)
				$("<li></li>").append($("<time></time>").text(waktu(x.at)), $("<div></div>").append(
					$("<b></b>").text(kata(l.code, x.code)), $("<span></span>").text([x.plate, keterangan(x, l)].filter(Boolean).join(", ")))).appendTo(ul);
		}
		if (d.terpotong) $('<p class="kj-petunjuk"></p>').text("Sebagian kejadian tidak ditampilkan karena terlalu banyak.").appendTo(kotak);
	}).catch(() => kotak.empty().append($('<div class="fio-galat"></div>').text("Data belum bisa dimuat. Tutup, lalu coba lagi.")));
}
