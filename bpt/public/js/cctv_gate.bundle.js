// CCTV Gate: an SPBE gate camera live from the cloud relay (bpt/cctv.py, spec 2026-12-20-gate-cctv-live-design.md).
// The server lists what the user may watch (`daftar`) and signs a short-lived token per camera (`tiket`); hls.js sends
// it as a Bearer header on every request, so it never goes in a URL (Safari and iOS 17.1+ too, through hls.js's
// ManagedMediaSource; no native-HLS fallback). Calls are silent and every state is one plain line: never a dialog.
import Hls from "hls.js";

frappe.provide("bpt.cctv");

const TEKS = {
	pilih: "Pilih SPBE",
	sambung: "Menghubungkan...",
	gagal: "Kamera tidak terjangkau",
	kosong: "Tidak ada kamera yang bisa Anda lihat.",
	tanpaKamera: "Tidak ada kamera di SPBE ini",
	bukanCloud: "Fitur ini hanya ada di BPT Auto cloud.",
	browser: "Browser ini tidak didukung. Pakai Chrome, Edge, atau Safari terbaru.",
};
const TUNGGU_MS = 15000; // no fragment by then: unreachable
const PERBARUI_S = 60; // renew the token this long before it expires
const ULANG_S = 10; // a failed renewal is tried once more after this

// a server refusal as one plain line (Frappe hands a 417's error callback the parsed body, other codes the xhr)
function pesan(x) {
	try {
		const m = JSON.parse((x?.responseJSON || x)._server_messages);
		const teks = new DOMParser().parseFromString(String(JSON.parse(m[0]).message), "text/html").body.textContent;
		return teks.trim() || TEKS.gagal;
	} catch (e) {
		return TEKS.gagal;
	}
}
function panggil(method, args, type) {
	return new Promise((ok, gagal) =>
		frappe.call({ method, type, args, silent: true, callback: (r) => ok(r.message), error: (x) => gagal(pesan(x)) })
	);
}

bpt.cctv.pasang = function (page, wrapper) {
	const isi = $(`<div class="bpt-cctv" style="padding: 16px 0; max-width: 960px">
		<select class="form-control c-spbe" style="max-width: 360px; margin-bottom: 12px"></select>
		<div class="c-status text-muted" style="margin-bottom: 8px"></div>
		<button class="btn btn-default btn-sm c-ulang" style="display: none; margin-bottom: 12px">Coba lagi</button>
		<video class="c-video" muted playsinline style="display: none; width: 100%; background: #000; border-radius: 6px"></video>
	</div>`).appendTo(page.body);
	const pilihan = isi.find(".c-spbe"), status = isi.find(".c-status"), ulang = isi.find(".c-ulang");
	const video = isi.find(".c-video")[0];
	let daftar = [], dimuat = false, pilih = null, hls = null, token = null, tunggu = null, perbarui = null, giliran = 0, tampak = true;

	const tulis = (teks, bisaUlang) => {
		status.text(teks || "").toggle(!!teks);
		ulang.toggle(!!bisaUlang);
	};
	const berhenti = () => {
		giliran++; // answers of calls already on their way are dropped
		clearTimeout(tunggu);
		clearTimeout(perbarui);
		if (hls) hls.destroy();
		hls = token = null;
		video.style.display = "none";
	};
	const gagal = () => {
		berhenti();
		tulis(TEKS.gagal, true);
	};
	const kamera = () => (daftar.find((d) => d.kode === pilih) || {}).kamera || [];

	async function mulai() {
		berhenti();
		if (!pilih) return tulis(TEKS.pilih);
		if (!Hls.isSupported()) return tulis(TEKS.browser);
		// shortcut: the first camera only; a select of cameras once an SPBE has a second one
		const kam = kamera()[0];
		if (!kam) return tulis(TEKS.tanpaKamera);
		const nomor = giliran;
		tulis(TEKS.sambung);
		let t;
		try {
			t = await panggil("bpt.cctv.tiket", { spbe: pilih, kamera: kam }, "POST");
		} catch (m) {
			if (nomor === giliran) tulis(m, true);
			return;
		}
		if (nomor !== giliran) return;
		if (!t || t.pesan || !t.token) return tulis(t?.pesan || TEKS.gagal, true);
		token = t.token;
		// xhrSetup reads `token` on every request, so a renewed token takes over without reloading the stream
		hls = new Hls({ xhrSetup: (xhr) => xhr.setRequestHeader("Authorization", "Bearer " + token) });
		hls.on(Hls.Events.FRAG_LOADED, () => {
			clearTimeout(tunggu);
			tulis("");
		});
		hls.on(Hls.Events.ERROR, (_e, d) => d.fatal && nomor === giliran && gagal());
		hls.loadSource(t.url);
		hls.attachMedia(video);
		video.style.display = "";
		video.play().catch(() => {}); // muted autoplay; a refusal only leaves the play button
		tunggu = setTimeout(() => nomor === giliran && gagal(), TUNGGU_MS);
		jadwal(t.berlaku, nomor, kam);
	}
	// renew; a failed renewal tries once more ULANG_S later, while the old token still has most of its minute left
	function jadwal(berlaku, nomor, kam, coba = 0) {
		const detik = coba ? ULANG_S : Math.max(10, (Number(berlaku) || 600) - PERBARUI_S);
		perbarui = setTimeout(async () => {
			if (nomor !== giliran) return;
			let t;
			try {
				t = await panggil("bpt.cctv.tiket", { spbe: pilih, kamera: kam }, "POST");
			} catch (m) {
				t = null;
			}
			if (nomor !== giliran) return;
			if (!t || !t.token) return coba ? gagal() : jadwal(berlaku, nomor, kam, 1);
			token = t.token;
			jadwal(t.berlaku, nomor, kam);
		}, detik * 1000);
	}

	pilihan.on("change", () => {
		pilih = pilihan.val() || null;
		mulai();
	});
	ulang.on("click", () => (dimuat ? mulai() : muatDaftar()));
	document.addEventListener("visibilitychange", () => {
		if (document.hidden) berhenti();
		else if (tampak && pilih) mulai();
	});
	$(wrapper).on("hide", () => {
		tampak = false;
		berhenti();
	});
	$(wrapper).on("show", () => {
		if (tampak) return;
		tampak = true;
		if (pilih) mulai();
	});

	pilihan.hide();
	if (!frappe.boot.bpt_cctv) {
		tulis(TEKS.bukanCloud);
		return { berhenti };
	}
	// a server or network error is not "nothing for you": the error line with "Coba lagi", which loads the list again
	const muatDaftar = () => {
		dimuat = false;
		tulis(TEKS.sambung);
		panggil("bpt.cctv.daftar", {}, "GET")
			.then((r) => {
				dimuat = true;
				daftar = Array.isArray(r) ? r : [];
				if (!daftar.length) return tulis(TEKS.kosong);
				pilihan.empty().append($("<option>").val("").text(TEKS.pilih));
				for (const d of daftar) pilihan.append($("<option>").val(d.kode).text(`${d.nama || d.kode} (${d.kode})`));
				pilihan.show();
				tulis(TEKS.pilih);
			})
			.catch((m) => tulis(m, true));
	};
	muatDaftar();
	return { berhenti };
};
