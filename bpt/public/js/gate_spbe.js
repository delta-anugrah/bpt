// Shared by the two gate screens of an SPBE, Kunjungan Truk and Kejadian Gate: the hold codes in plain words, a gate
// photo as a safe thumbnail, label-value fields, and the live room of the SPBE shown. Every value goes in as text.
// the gate's hold codes (spbe-gate) and override actions in plain words; an unknown code is shown as sent
export const HOLD = {
	QTY_MISMATCH: "Selisih jumlah",
	LICENSE_EXPIRED: "SIM AMT kedaluwarsa",
	DOCUMENT_NOT_FOUND: "Dokumen tidak ditemukan",
	DOC_NOT_FOUND: "Dokumen tidak ditemukan",
	VEHICLE_BLOCKED: "Kendaraan diblokir",
	PRODUCT_MISMATCH: "Produk tidak sesuai",
	VEHICLE_COMPANY_MISMATCH: "Kendaraan bukan milik perusahaan",
	UNLOADING_INCOMPLETE: "Bongkar belum selesai",
	QC_MISSING: "QC belum dilakukan",
	KIR_EXPIRED: "KIR kedaluwarsa",
	FACE_MISMATCH: "Wajah tidak cocok",
	DOC_EXPIRED: "Dokumen kedaluwarsa",
	VEHICLE_UNKNOWN: "Kendaraan tidak dikenal",
	RFID_MISSING: "Tag RFID tidak terbaca",
	ANPR_MISS: "Plat tidak terbaca kamera",
	PLATE_RFID_MISMATCH: "Plat tidak cocok dengan tag RFID",
	TAG_CHOICE: "Beberapa truk terbaca sekaligus",
	DOC_CONFLICT: "Nomor dokumen ganda",
	DOC_CANCELLED: "Dokumen sudah dibatalkan",
	DOC_USED: "Dokumen sudah dipakai",
	DOC_NOT_YET: "Dokumen belum berlaku",
	DOC_WRONG_TYPE: "Jenis dokumen salah",
	DOC_WRONG_VEHICLE: "Dokumen untuk kendaraan lain",
	DOC_WRONG_COMPANY: "Dokumen untuk perusahaan lain",
	NO_DOCUMENT: "Tanpa dokumen",
	FACE_TIMEOUT: "Wajah tidak terbaca",
	LIVENESS_FAIL: "Wajah dikira foto atau layar",
	NO_ENROLLED_CREW: "AMT belum terdaftar wajahnya",
	CREW_SUBSTITUTE: "AMT dari PT lain",
	NO_OPEN_VISIT: "Tidak ada catatan truk masuk",
	CHECKLIST_TIMEOUT: "Checklist belum diisi",
	CHECKLIST_FAIL: "Checklist tidak lengkap",
	FACILITY_WAIT: "Menunggu fasilitas siap",
};

/** Any JSON value as text: an empty one is "", an object its JSON (its own `toString` is never called). */
export const teks = (v) => (v === null || v === undefined || v === "" ? "" : typeof v === "object" ? JSON.stringify(v) : String(v));
/** The word `peta` has for a value, else the value as it came. */
export const kata = (peta, v) => (Object.hasOwn(peta, teks(v)) ? peta[teks(v)] : teks(v));

/** "-" for an empty cell, so a blank never reads as missing. */
export const kosong = () => {
	const s = document.createElement("span");
	s.className = "text-muted";
	s.textContent = "-";
	return s;
};

/** A word in its colour, for everyone who sees it: how a vehicle went through, and what opened the barrier (Abel 2026-12-31). */
export const status = (teks, warna) => `<span class="fio-status ${warna || "netral"}">${frappe.utils.escape_html(String(teks ?? ""))}</span>`;
export const WARNA_PROSES = { YES: "positif", NO: "negatif", UNKNOWN: "kritis", CHECKING: "info", NO_VEHICLE: "netral", MOTORCYCLE: "netral" };
export const BUKAN = ["NO_VEHICLE", "MOTORCYCLE"]; // nothing passed: no plate to miss (bpt/kejadian.py)
export const WARNA_BUKA = { PASS: "positif", HAND: "kritis", EMERGENCY: "kritis", NOT_APP: "negatif", UNKNOWN: "kritis" };

/** [label, value] pairs as Fiori Object Page fields: the label over its value (text, or a node). */
export const pasangan = (baris) => {
	const t = document.createElement("div");
	t.className = "fio-pasang";
	for (const [a, b] of baris) {
		const sel = document.createElement("div");
		const label = document.createElement("div");
		label.className = "fio-pasang-label";
		label.textContent = `${a}:`;
		const nilai = document.createElement("div");
		nilai.className = "fio-pasang-nilai";
		if (b instanceof Node) nilai.appendChild(b);
		else if (b === null || b === undefined || b === "") nilai.appendChild(kosong());
		else nilai.textContent = b;
		sel.append(label, nilai);
		t.appendChild(sel);
	}
	return t;
};

// the gate's CCTV photo of a pass (Abel 2026-12-21): a thumbnail opening the full image. The server blanks it for a
// user outside the CCTV rule (cctv.boleh_lihat); only a file path of this site is used as a link
export const fotoSah = (url) => typeof url === "string" && /^\/(private\/)?files\/[^"'<>\\]+$/.test(url);
export function foto(url, judul) {
	if (!fotoSah(url)) return "";
	const a = document.createElement("a");
	a.href = url;
	a.target = "_blank";
	a.rel = "noopener";
	a.className = "dk-foto";
	a.title = judul;
	const img = document.createElement("img");
	img.src = url;
	img.alt = judul;
	img.loading = "lazy";
	img.style.cssText = "width:64px;height:36px;object-fit:cover;border-radius:4px;display:block;background:#eef2fa";
	a.appendChild(img);
	return a;
}

/**
 * Refetch (`segar`) when the gate data of the SPBE shown changes: its doc room is joined while the page is on screen, and
 * showing the page again or a reconnect refetches too. A change of gate events alone counts only with `kejadian`. Answers {pindah(code)}: another SPBE is shown (null: none).
 */
export function langsungSpbe(wrapper, segar, kejadian = false) {
	let pilih = null;
	let tampak = true;
	let coba = null;
	// Frappe drops a doc_subscribe within 1 s of the last one, so try again until the room is really joined
	const masuk = () => {
		clearInterval(coba);
		const tick = () => {
			if (!pilih || !tampak || frappe.realtime.open_docs?.has(`SPBE:${pilih}`)) return clearInterval(coba);
			frappe.realtime.doc_subscribe("SPBE", pilih);
		};
		coba = setInterval(tick, 1100);
		tick();
	};
	const keluar = () => {
		clearInterval(coba);
		if (pilih) frappe.realtime.doc_unsubscribe("SPBE", pilih);
	};

	const kabar = (e) => e && e.spbe === pilih && tampak && (kejadian || !e.kejadian) && segar();
	// a reconnect gives a new socket with no rooms while open_docs still says joined (as BPT Live, twin.md)
	const sambung = () => {
		if (!pilih || !tampak) return;
		frappe.realtime.open_docs?.delete(`SPBE:${pilih}`);
		masuk();
		segar();
	};
	const dengar = () => {
		frappe.realtime.on("bpt_spbe", kabar);
		frappe.realtime.on("connect", sambung);
	};
	dengar();
	$(wrapper).on("hide", () => {
		tampak = false;
		keluar();
		frappe.realtime.off("bpt_spbe", kabar);
		frappe.realtime.off("connect", sambung);
	});
	$(wrapper).on("show", () => {
		if (tampak) return;
		tampak = true;
		dengar();
		masuk();
		segar();
	});
	return {
		pindah(kode) {
			if (kode === pilih) return;
			keluar();
			pilih = kode;
			masuk();
		},
	};
}
