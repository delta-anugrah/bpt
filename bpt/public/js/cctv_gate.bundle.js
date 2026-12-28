// CCTV Gate: an SPBE gate camera live from the cloud relay (bpt/cctv.py, spec 2026-12-20-gate-cctv-live-design.md).
// The server lists what the user may watch (`daftar`) and signs a short-lived token per camera (`tiket`); hls.js sends
// it as a Bearer header on every request, so it never goes in a URL (Safari and iOS 17.1+ too, through hls.js's
// ManagedMediaSource; no native-HLS fallback). Calls are silent and every state is one plain line: never a dialog.
import Hls from "hls.js";

frappe.provide("bpt.cctv");

const TEKS = {
	pilih: "Pilih SPBE",
	awal: "Pilih SPBE dulu untuk melihat kameranya.",
	sambung: "Menghubungkan...",
	gagal: "Kamera tidak terjangkau",
	kosong: "Tidak ada kamera yang bisa Anda lihat.",
	tanpaKamera: "Tidak ada kamera di SPBE ini",
	bukanCloud: "Fitur ini hanya ada di BPT Auto.",
	browser: "Browser ini tidak didukung. Pakai Chrome, Edge, atau Safari terbaru.",
	tanpaPc: "PC SPBE belum terpasang di SPBE ini.",
};
// the SPBE's PC SPBE as `daftar` reports it (cctv._pc): without it the relay has nothing to play, so the page says so
// instead of an endless "Menghubungkan..." and asks again every CEK_MS, resuming the video once the PC is back
const CEK_MS = 30000;
const teksPc = (pc) =>
	pc.status === "tidak-ada"
		? TEKS.tanpaPc
		: "PC SPBE sedang tidak terhubung. " +
		  (pc.terakhir ? `Terakhir terhubung ${frappe.datetime.str_to_user(pc.terakhir)}.` : "Belum pernah terhubung.");
// no fragment by then: unreachable. Above the relay's 20 s sourceOnDemandStartTimeout (deploy/live/relay.yml.j2),
// itself above the PC's 15 s camera start: a slow camera start reads as slow, not as down
const TUNGGU_MS = 25000;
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
	// Until an SPBE is picked the card (`c-awal`) is a light, empty card with one line: no black stage, no toolbar (Abel 2026-12-25).
	// SAP Fiori look (fiori_cctv.bundle.css, body.bpt-fiori): header with the SPBE pick on its right, then one card whose stage holds the
	// video full width, the plain state line over it, the P mark while connecting, and a small badge while a renewed
	// player warms up behind the one playing
	const isi = $(`<div class="bpt-cctv fio-halaman">
		<div class="fio-kepala"><div><h2 class="fio-judul">CCTV Gate</h2>
			<div class="fio-subjudul">Kamera gate SPBE, langsung dari lokasi.</div></div>
			<div class="fio-filter c-filter" style="display: none"><label>SPBE<select class="form-control c-spbe"></select></label></div></div>
		<div class="fio-kartu c-kartu c-awal">
			<div class="fio-toolbar"><h3 class="fio-toolbar-judul c-judul">Kamera</h3>
				<div class="fio-aksi"><span class="fio-status positif c-langsung" style="display: none">Langsung</span>
				<button type="button" class="fio-tombol c-penuh" disabled>Layar penuh</button></div></div>
			<div class="c-panggung">
				<div class="c-muat" style="display: none"></div>
				<div class="c-pesan"><div class="c-ikon">${frappe.utils.icon("cctv", "xl")}</div><div class="c-status"></div>
					<button type="button" class="fio-tombol c-ulang" style="display: none">Coba lagi</button></div>
				<div class="c-segar" style="display: none">Memperbarui sambungan…</div>
			</div></div></div>`).appendTo(page.body);
	const pilihan = isi.find(".c-spbe"), status = isi.find(".c-status"), ulang = isi.find(".c-ulang");
	const kartu = isi.find(".c-kartu")[0], panggung = isi.find(".c-panggung")[0], muat = isi.find(".c-muat"), segar = isi.find(".c-segar");
	const langsung = isi.find(".c-langsung"), penuh = isi.find(".c-penuh"), judul = isi.find(".c-judul");
	// MediaMTX reads the token once, on the playlist that opens an HLS session, and ends that session at the token's
	// exp: a renewed token needs a new player. The new one warms up off screen and takes over once it plays.
	const videoBaru = (cadangan) =>
		$(`<video class="c-video${cadangan ? " c-cadangan" : ""}" muted playsinline style="display: none"></video>`).appendTo(panggung)[0];
	let video = videoBaru();
	let daftar = [], dimuat = false, pilih = null, hls = null, cadangan = null, tunggu = null, perbarui = null, giliran = 0, tampak = true;
	let mati = false; // the line shown is the PC notice (teksPc), not a stream state

	// one state: a line (with "Coba lagi" when it can be retried), or the P mark while connecting, or nothing (playing)
	const tulis = (teks, bisaUlang, memuat) => {
		status.text(teks || "").toggle(!!teks);
		ulang.toggle(!!bisaUlang);
		muat.toggle(!!memuat);
		kartu.classList.toggle("c-awal", !pilih);
		isi.find(".c-pesan").toggle(!!teks || !!bisaUlang);
		panggung.classList.toggle("c-tayang", !teks && !memuat);
		langsung.toggle(!teks && !memuat && video.style.display !== "none");
	};
	const buang = (p) => {
		if (!p) return;
		p.h.destroy();
		p.el.remove();
	};
	const berhenti = () => {
		giliran++; // answers of calls already on their way are dropped
		clearTimeout(tunggu);
		clearTimeout(perbarui);
		if (hls) hls.destroy();
		buang(cadangan);
		hls = cadangan = null;
		video.style.display = "none";
		video.removeAttribute("controls");
		segar.hide();
		langsung.hide();
		penuh.prop("disabled", true);
	};
	const kamera = () => (daftar.find((d) => d.kode === pilih) || {}).kamera || [];
	// an older server sends no `pc`: counted online, the stream states alone as before
	const pcSaya = () => (daftar.find((d) => d.kode === pilih) || {}).pc || { status: "online" };
	const tulisPc = () => {
		berhenti();
		mati = true;
		tulis(teksPc(pcSaya()));
	};
	// a stream that fails while the PC is offline is the PC notice; while it is online, "Coba lagi" as before
	const gagal = () => {
		if (pcSaya().status !== "online") return tulisPc();
		berhenti();
		tulis(TEKS.gagal, true);
	};
	// one player: its own token, sent as a Bearer header on every request (never in a URL)
	const pemutar = (url, token, el) => {
		const h = new Hls({ xhrSetup: (xhr) => xhr.setRequestHeader("Authorization", "Bearer " + token) });
		h.loadSource(url);
		h.attachMedia(el);
		// muted autoplay; a refusal (a power-saving browser) gives the video its own controls to start it by hand
		el.play().catch((e) => {
			if (e?.name !== "NotAllowedError" || el !== video) return;
			el.controls = true;
			if (hls) tulis("");
		});
		return h;
	};

	async function mulai() {
		berhenti();
		mati = false;
		if (!pilih) return tulis(TEKS.awal);
		if (pcSaya().status !== "online") return tulisPc();
		if (!Hls.isSupported()) return tulis(TEKS.browser);
		// shortcut: the first camera only; a select of cameras once an SPBE has a second one
		const kam = kamera()[0];
		if (!kam) return tulis(TEKS.tanpaKamera);
		const nomor = giliran;
		tulis(TEKS.sambung, false, true);
		let t;
		try {
			t = await panggil("bpt.cctv.tiket", { spbe: pilih, kamera: kam }, "POST");
		} catch (m) {
			if (nomor === giliran) tulis(m, true);
			return;
		}
		if (nomor !== giliran) return;
		if (!t || t.pesan || !t.token) return tulis(t?.pesan || TEKS.gagal, true);
		const el = video;
		// the P mark stays until the first frame plays; a fragment in only stops the "unreachable" timer
		el.addEventListener("playing", () => nomor === giliran && el === video && tulis(""), { once: true });
		video.style.display = "";
		const h = (hls = pemutar(t.url, t.token, video));
		h.on(Hls.Events.FRAG_LOADED, () => clearTimeout(tunggu));
		h.on(Hls.Events.ERROR, (_e, d) => d.fatal && nomor === giliran && h === hls && gagal());
		penuh.prop("disabled", !bisaPenuh());
		tunggu = setTimeout(() => nomor === giliran && gagal(), TUNGGU_MS);
		jadwal(t.berlaku, nomor, kam);
	}
	// a renewed token: a second player on an off-screen <video>; once it plays it replaces the first. If it fails,
	// the first plays on and a new token and player are tried after ULANG_S, while the old token still has time
	// (a second failure in a row: the error line with "Coba lagi").
	function ganti(t, nomor, kam) {
		buang(cadangan);
		const el = videoBaru(true);
		el.style.display = "";
		segar.show();
		const p = (cadangan = { el, h: pemutar(t.url, t.token, el) });
		p.h.on(Hls.Events.ERROR, (_e, d) => {
			if (!d.fatal) return;
			if (cadangan === p) {
				buang(p);
				cadangan = null;
				segar.hide();
				if (nomor !== giliran) return;
				clearTimeout(perbarui);
				jadwal(t.berlaku, nomor, kam, 1);
			} else if (nomor === giliran && p.h === hls) gagal();
		});
		el.addEventListener(
			"playing",
			() => {
				if (cadangan !== p || nomor !== giliran) return;
				const lama = { h: hls, el: video };
				hls = p.h;
				video = el;
				cadangan = null;
				el.classList.remove("c-cadangan");
				segar.hide();
				buang(lama);
			},
			{ once: true }
		);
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
			ganti(t, nomor, kam);
			jadwal(t.berlaku, nomor, kam);
		}, detik * 1000);
	}

	// full screen: the card, so its toolbar's button still leaves it (the player inside is swapped every few minutes),
	// else iOS's own video full screen
	const layarPenuh = () => document.fullscreenElement || document.webkitFullscreenElement;
	const bisaPenuh = () => !!(kartu.requestFullscreen || kartu.webkitRequestFullscreen || video.webkitEnterFullscreen);
	const tukarPenuh = () => {
		if (video.style.display === "none") return;
		if (layarPenuh()) return (document.exitFullscreen || document.webkitExitFullscreen).call(document);
		const minta = kartu.requestFullscreen || kartu.webkitRequestFullscreen;
		const jalan = minta ? minta.call(kartu) : video.webkitEnterFullscreen?.();
		jalan?.catch?.(() => {}); // refused (an iframe without allowfullscreen): the button simply does nothing
	};
	const ikutPenuh = () => penuh.text(layarPenuh() === kartu ? "Keluar layar penuh" : "Layar penuh");
	document.addEventListener("fullscreenchange", ikutPenuh);
	document.addEventListener("webkitfullscreenchange", ikutPenuh);
	penuh.on("click", tukarPenuh);
	$(panggung).on("dblclick", tukarPenuh);

	pilihan.on("change", () => {
		const d = daftar.find((x) => x.kode === pilihan.val());
		judul.text(d ? `${d.nama || d.kode} · ${(d.kamera || [])[0] || "Kamera"}` : "Kamera");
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

	if (!frappe.boot.bpt_cctv) {
		tulis(TEKS.bukanCloud);
		return { berhenti };
	}
	// a server or network error is not "nothing for you": the error line with "Coba lagi", which loads the list again
	const muatDaftar = () => {
		dimuat = false;
		tulis(TEKS.sambung, false, true);
		panggil("bpt.cctv.daftar", {}, "GET")
			.then((r) => {
				dimuat = true;
				daftar = Array.isArray(r) ? r : [];
				if (!daftar.length) return tulis(TEKS.kosong);
				pilihan.empty().append($("<option>").val("").text(TEKS.pilih));
				for (const d of daftar) pilihan.append($("<option>").val(d.kode).text(`${d.nama || d.kode} (${d.kode})`));
				isi.find(".c-filter").toggle(daftar.length > 1);
				if (daftar.length === 1) return pilihan.val(daftar[0].kode).trigger("change"); // nothing to choose: straight to its camera
				tulis(TEKS.awal);
			})
			.catch((m) => tulis(m, true));
	};
	// the PC's state again every CEK_MS while the page shows: back online resumes the video, gone offline shows the
	// notice unless the video still plays (the PC's report can lag its stream); a failed call changes nothing
	const periksa = () => {
		if (document.hidden || !tampak || !dimuat) return;
		panggil("bpt.cctv.daftar", {}, "GET")
			.then((r) => {
				if (!Array.isArray(r) || !r.length) return;
				daftar = r;
				if (!pilih) return;
				if (pcSaya().status === "online") {
					if (mati) mulai();
				} else if (mati ? status.text() !== teksPc(pcSaya()) : !panggung.classList.contains("c-tayang")) tulisPc();
			})
			.catch(() => {});
	};
	setInterval(periksa, CEK_MS);
	muatDaftar();
	return { berhenti };
};
