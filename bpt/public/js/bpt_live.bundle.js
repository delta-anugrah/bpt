// Loaded on demand by the BPT Live page (frappe.require("bpt_live.bundle.js")); three.js is bundled from this app's node_modules.
import { mount } from "./bpt_live/twin.js";
import { mount as mount14 } from "./bpt_live/twin14.js";
import { mount as mountCym } from "./bpt_live/twin_cym.js";
import { mount as mountUjb } from "./bpt_live/twin_ujb.js";
import { mountPeta, lipat } from "./bpt_live/peta.js";

frappe.provide("bpt.live");
// BPTs with a twin of their own, by BPT code: Sumedang's (tools/port_twin14.py, Jesse 2026-10-21), PT CIAYUMAJAKUNING GAS's
// (CMG) from Jesse's drawing of BPT Ciayu (tools/port_twin_cym.py, 2026-11-03), Ujung Berung's static one from its scan
// (tools/port_twin_ujb.py, 2026-11-17); the rest get the default (19-station) one
const TWIN_SENDIRI = { SMD: mount14, CMG: mountCym, UJB: mountUjb };
// Pertamina's list of registered BPTs is Pertamina's view of its network: bpt.api.peta sends it only to its roles (and
// System Managers; a MOR user only its MOR's rows), never in this bundle, which anyone can download (audit 2026-10-26)
// Map copies (Jesse 2026-10-22): a registered BPT with coordinates and no records of its own is a site too, a copy of its
// MOR's real BPT (the template) with the numbers scaled by a factor fixed per name (0.55-1.45) and the pass rate moved by up
// to 0.6 points. No records: only the map and the twin know them (not the Asisten, Laporan or lists), and nothing in a
// copy's twin links to the template's records. `maya` holds the template's name. A copy gets the default (19-station) twin, so
// its template is a sample BPT (data_contoh) on that twin (not in TWIN_SENDIRI), its MOR's if it has one (Jesse 2026-10-29);
// failing that one on a twin of its own, whose stations go on the default twin by role (salin).
const acak = (nama) => [...nama].reduce((h, ch) => (h * 31 + ch.charCodeAt(0)) | 0, 20261022) >>> 0;
const faktor = (nama) => 0.55 + ((acak(nama) % 1000) / 1000) * 0.9;
function skala(k = {}, nama) {
	const f = faktor(nama), geser = (((acak(nama) >>> 10) % 121) - 60) / 100;
	const p = Math.round((k.processed || 0) * f), rate = Math.min(99.8, Math.max(80, (k.processed ? (100 * k.lulus) / k.processed : 97) + geser));
	const l = Math.round((p * rate) / 100), bagi = (n) => Math.floor((n || 0) * ((p - l) / (k.afkir || 1)));
	const out = { ...k, processed: p, lulus: l, afkir: p - l, pass_rate: p ? Math.round((1000 * l) / p) / 10 : 0, functional_test: Math.round((k.functional_test || 0) * f) };
	// the reasons add up to afkir (what floor() left over goes to the biggest), the pass lanes to lulus (rest on OK), and
	// the PAS AFKIR lane is the Berat afkir, as in a real snapshot
	const R = ["afkir_pengembangan", "afkir_berat", "afkir_bocor", "afkir_tebal"].filter((a) => a in k);
	R.forEach((a) => (out[a] = bagi(k[a])));
	const top = R.reduce((m, a) => ((k[a] || 0) > (k[m] || 0) ? a : m), R[0]);
	if (top) out[top] += out.afkir - R.reduce((t, a) => t + out[a], 0);
	if (k.lanes) {
		out.lanes = Object.fromEntries(Object.entries(k.lanes).filter(([j]) => j !== "AFKIR").map(([j, n]) => [j, Math.floor((n * l) / (k.lulus || 1))]));
		out.lanes.OK = (out.lanes.OK || 0) + l - Object.values(out.lanes).reduce((a, b) => a + b, 0);
		if ("AFKIR" in k.lanes) out.lanes.AFKIR = out.afkir_berat ?? 0;
	}
	return out;
}
// a copy's code: its initials (without PT/CV), 3 characters, unique among the codes already in use
function kodeDari(nama, pakai) {
	const huruf = nama.replace(/^(PT|CV)\.?\s+/i, "").replace(/[^A-Za-z0-9 ]/g, "").toUpperCase();
	let kode = (huruf.split(/\s+/).map((w) => w[0] || "").join("") + huruf.replace(/\s+/g, "")).slice(0, 3);
	for (let n = 2; pakai.has(kode); n++) kode = kode.slice(0, 2) + n;
	pakai.add(kode);
	return kode;
}
// sites (bpt.api.peta) plus the copies a user with Pertamina's list may see: a Pertamina MOR user only its own MOR's.
// The template is a sample BPT only (data_contoh): a real bengkel's numbers never appear under another name; with no
// sample BPT there are no copies (Abel 2026-11-06)
function denganSalinan(real, mor, terdaftar = []) {
	const ada = new Set(real.map((s) => lipat(s.name))), pakai = new Set(real.map((s) => s.kode));
	const salinan = terdaftar
		.filter((t) => t.lat != null && t.lon != null && (!mor || t.mor === +mor) && !ada.has(lipat(t.nama)))
		.flatMap((t) => {
			// a sample BPT only (Abel: a real bengkel's figures never stand in for a copy's)
			const contoh = real.filter((s) => s.data_contoh);
			const pola = contoh.find((s) => +s.mor === t.mor && !TWIN_SENDIRI[s.kode]) || contoh.find((s) => !TWIN_SENDIRI[s.kode])
				|| contoh.find((s) => +s.mor === t.mor) || contoh[0];
			return pola ? [{ name: t.nama, kode: kodeDari(t.nama, pakai), area: t.kota, mor: t.mor, lintang: t.lat, bujur: t.lon,
				date_label: pola.date_label, data_contoh: pola.data_contoh, otomasi: t.otomasi || "", kpis: skala(pola.kpis, t.nama), maya: pola.name }] : [];
		});
	return [...real, ...salinan];
}
// a copy's twin: the template's snapshot under the copy's name, its numbers scaled like its pin's, no links to records
const salin = (snap, s) => ({
	...snap,
	plant: { ...snap.plant, name: s.name, kode: s.kode, area: s.area },
	// only each station's number and role (kunci): the twin keeps its own §7 names, modes and operators, not the template's
	// (Sumedang's 14 would name the sandblaster "Seal Tape Katup"), and they run: the template's live faults are its own
	stations: (snap.stations || []).map(({ no, kunci }) => ({ no, kunci, status: "Production" })),
	kpis: skala(snap.kpis, s.name),
	per_station: Object.fromEntries(Object.entries(snap.per_station || {}).map(([n, v]) => [n, Math.round(v * faktor(s.name))])),
	recent: [],
	recent_afkir: [],
});
// The last mounted twin is bpt.live.twin, so Asisten BPT can move its camera (twin.perintah). This lives here, not in
// the page script: Desk caches page scripts in localStorage until `bench clear-cache`, while this bundle is hashed.
bpt.live.mount = (...args) => (bpt.live.twin = mount(...args));

// The switch between the map and a BPT goes through the PERTA PAS mark (Jesse 2026-10-20): the view zooms and blurs
// into white while the mark settles in the middle; it breathes while a BPT loads; then the mark and the white fade out
// together as the next view sharpens. The classes keep their names for the tests: .awan.tutup = covered,
// .awan.lewat = opening.
const MARK = "/assets/bpt/images/perta-pas-mark.svg";
const AWAN_CSS = `:host{position:absolute;inset:0;pointer-events:none;overflow:hidden;font:13px/1.4 var(--font-stack, Inter, system-ui, sans-serif)}
.awan{position:absolute;inset:0}
.awan.tutup{pointer-events:auto}
.layar{position:absolute;inset:0;background:radial-gradient(ellipse at 50% 45%,#fff 45%,#f2f6fb);opacity:0;transition:opacity .45s cubic-bezier(.4,0,.2,1)}
.awan.tutup .layar{opacity:1}
.awan.lewat .layar{transition:opacity .65s cubic-bezier(.4,0,.2,1)}
.logo{position:absolute;left:50%;top:50%;width:132px;height:132px;margin:-66px 0 0 -66px;background:url(${MARK}) center/contain no-repeat;
  opacity:0;transform:scale(.86);transition:opacity .35s ease .15s,transform .6s cubic-bezier(.2,.8,.2,1) .15s}
.awan.tutup .logo{opacity:1;transform:scale(1);animation:napas 1.8s ease-in-out .9s infinite alternate}
.awan.lewat .logo{opacity:0;transform:scale(1);transition:opacity .65s cubic-bezier(.4,0,.2,1)}
@keyframes napas{to{transform:scale(1.04)}}
.muat{position:absolute;left:50%;top:calc(50% + 92px);width:120px;height:2px;margin-left:-60px;border-radius:2px;overflow:hidden;
  background:#e3eaf3;opacity:0;transition:opacity .3s}
.muat::after{content:"";position:absolute;inset:0;width:40%;border-radius:2px;background:#0455b5;animation:jalan 1.1s ease-in-out infinite}
.awan.tutup .muat{opacity:1;transition-delay:1.4s}
@keyframes jalan{from{transform:translateX(-100%)}to{transform:translateX(250%)}}
.msg{position:absolute;left:0;right:0;top:calc(50% + 108px);text-align:center;font-weight:500;font-size:13px;color:#5d6b85;opacity:0;transition:opacity .2s}
.msg.on{opacity:1}
@media (prefers-reduced-motion:reduce){.logo,.awan.tutup .logo{transform:none;animation:none}}
/* Kembali: its own card at the top-left, the height of the headers beside it (the twin's bar, the map's header) */
.kembali{position:absolute;top:12px;left:16px;width:54px;height:54px;display:grid;place-items:center;pointer-events:auto;cursor:pointer;
  border:1px solid rgb(15 23 42/.08);border-radius:14px;background:#fff;color:#0f1b33;box-shadow:0 4px 16px rgb(15 23 42/.12);transition:opacity .2s,background .15s}
.kembali:hover{background:#eef3fc;color:#0455b5}
/* over the map (satellite photo, peta.js) Kembali is frosted white glass like the map's header, no white rim (Jesse 2026-10-22) */
.kembali.gelap{background:rgb(255 255 255/.45);-webkit-backdrop-filter:blur(18px) saturate(1.6);backdrop-filter:blur(18px) saturate(1.6);
  border-color:transparent;box-shadow:0 10px 30px rgb(2 10 13/.32)}
.kembali.gelap:hover{background:rgb(255 255 255/.65)}
.kembali svg{width:22px;height:22px}
.awan.tutup ~ .kembali,.awan.lewat ~ .kembali{opacity:0;pointer-events:none}
/* the pill at the bottom: Peta, on a twin when there are 2+ BPTs */
.aksi{position:absolute;left:50%;bottom:20px;transform:translateX(-50%);display:flex;gap:8px;pointer-events:auto;transition:opacity .2s}
.awan.tutup ~ .aksi,.awan.lewat ~ .aksi{opacity:0;pointer-events:none}
.aksi button{display:flex;align-items:center;gap:8px;height:40px;padding:0 16px;
  border:0;border-radius:999px;background:#fff;color:#0f1b33;font:600 13px var(--font-stack, Inter, system-ui, sans-serif);cursor:pointer;
  box-shadow:0 6px 24px rgba(20,40,90,.16),0 1px 3px rgba(20,40,90,.1)}
.aksi button:hover{background:#eef3fc;color:#0455b5}
.aksi button[hidden]{display:none}
.aksi svg{width:18px;height:18px}
/* the copy's "Data per" badge, bottom-right; the warning class when the data is more than 10 minutes behind */
.data-per{position:absolute;right:20px;bottom:20px;padding:6px 12px;border-radius:999px;background:#fff;color:#0f1b33;
  font:600 12px var(--font-stack, Inter, system-ui, sans-serif);box-shadow:0 6px 24px rgba(20,40,90,.16),0 1px 3px rgba(20,40,90,.1);
  pointer-events:none;transition:opacity .2s}
.awan.tutup ~ .data-per,.awan.lewat ~ .data-per{opacity:0}
.data-per.peringatan{background:#fff4e0;color:#8a4b00}
/* a deactivated bengkel's twin (Plant Floor.bpt_nonaktif, Abel 2026-11-06): grey, above the "Data per" badge's place */
.nonaktif{position:absolute;right:20px;bottom:64px;padding:6px 12px;border-radius:999px;background:#e8ebf0;color:#3d4a60;
  font:700 12px var(--font-stack, Inter, system-ui, sans-serif);letter-spacing:.04em;box-shadow:0 6px 24px rgba(20,40,90,.16),0 1px 3px rgba(20,40,90,.1);
  pointer-events:none;transition:opacity .2s}
.awan.tutup ~ .nonaktif,.awan.lewat ~ .nonaktif{opacity:0}
/* the weighing station's camera (bpt/kamera.py, Abel 2026-11-15): the newest panorama and its read, bottom centre */
.kamera{position:absolute;left:50%;bottom:20px;transform:translateX(-50%);width:min(600px,calc(100% - 32px));background:#fff;color:#0f1b33;
  border-radius:14px;box-shadow:0 10px 32px rgba(20,40,90,.2),0 1px 3px rgba(20,40,90,.1);pointer-events:auto;transition:opacity .2s;overflow:hidden}
.awan.tutup ~ .kamera,.awan.lewat ~ .kamera{opacity:0}
.kamera .kep{display:flex;align-items:center;gap:8px;padding:9px 14px;font-weight:700;font-size:12px;letter-spacing:.03em;cursor:pointer;user-select:none}
.kamera .kep .titik{width:8px;height:8px;border-radius:50%;background:#e5322d;box-shadow:0 0 0 3px rgba(229,50,45,.18);animation:kdenyut 1.6s infinite}
@keyframes kdenyut{50%{opacity:.35}}
.kamera .kep .n{margin-left:auto;font-weight:600;color:#5d6b85}
.kamera.lipat .isi{display:none}
.kamera .gulir{overflow-x:auto;background:#1b2333;scrollbar-width:thin}
.kamera .foto{display:block;width:100%;height:auto;cursor:zoom-in;border:0}
.kamera .ket{display:grid;grid-template-columns:1fr auto;gap:2px 12px;padding:10px 14px 4px;align-items:center}
.kamera .seri{font:700 18px/1.2 ui-monospace,SFMono-Regular,Menlo,monospace;letter-spacing:.02em}
.kamera .lbl{font-size:11px;color:#5d6b85}
.kamera .chip{justify-self:end;padding:3px 10px;border-radius:999px;font-weight:700;font-size:12px}
.kamera .chip{background:#eef1f6;color:#5d6b85}.kamera .chip.ok{background:#e3f6e8;color:#14743a}.kamera .chip.ng{background:#fde8e7;color:#b3261e}.kamera .bawah{display:flex;align-items:center;gap:6px;padding:6px 14px 12px}
.kamera .thumb{width:64px;height:28px;object-fit:cover;border-radius:4px;border:2px solid transparent;cursor:pointer;background:#1b2333}
.kamera .thumb.on{border-color:#0455b5}
.kamera .buka{margin-left:auto;border:0;background:#eef3fc;color:#0455b5;border-radius:999px;padding:5px 12px;font-weight:600;font-size:12px;font-family:inherit;cursor:pointer}
.kamera-besar{position:absolute;inset:0;background:rgba(10,16,30,.88);display:flex;flex-direction:column;justify-content:center;pointer-events:auto;cursor:zoom-out;z-index:5}
.kamera-besar .gulir{overflow-x:auto;padding:0 16px}
.kamera-besar img{display:block;width:100%;height:auto}
.kamera-besar .t{color:#fff;text-align:center;padding:12px;font-weight:600}
.kosong{position:absolute;inset:0;display:grid;place-items:center;color:#5d6b85;font-size:14px;pointer-events:auto;background:#eef2fa}`;
const KEMBALI_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="m12 19-7-7 7-7"/><path d="M19 12H5"/></svg>';
const PETA_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"><path d="M3 6l6-2 6 2 6-2v14l-6 2-6-2-6 2z"/><path d="M9 4v14M15 6v14"/></svg>';

// BPT Live with every BPT the user may read: the map (Indonesia's 8 MORs, then a MOR's BPTs; 2+ BPTs) and one twin at a
// time, switched under clouds. A Pertamina MOR user (bpt.api.peta's `mor`) stays on its region.
// host is the page's .bpt-live-host: the twin mounts into it; the map and the clouds are siblings with the same class,
// so the page's fit() places them too. At most two WebGL contexts are alive: the map (paused while hidden) and one twin.
bpt.live.halaman = (host) => {
	const ASSET = "/assets/bpt/images/";
	const sibling = (z) => {
		const el = document.createElement("div");
		el.className = "bpt-live-host";
		if (z) el.style.zIndex = z;
		host.parentNode.append(el);
		return el;
	};
	const petaHost = sibling(), ui = sibling(6);
	petaHost.style.display = "none";
	// Frappe's window shortcuts (shift+t, shift+/) take the shadow host as document.activeElement, so they ate a T or ? typed in
	// the map's search box: keys typed in an input under BPT Live stay there
	for (const el of [host, petaHost]) el.addEventListener("keydown", (e) => e.composedPath()[0].matches?.("input, textarea") && e.stopPropagation());
	const r = ui.attachShadow({ mode: "open" });
	r.innerHTML = `<style>${AWAN_CSS}</style><div class="awan"><div class="layar"></div><div class="logo"></div><div class="muat"></div><div class="msg"></div></div>`;
	const awan = r.querySelector(".awan"), msg = r.querySelector(".msg");
	const aksi = document.createElement("div");
	aksi.className = "aksi";
	aksi.innerHTML = `<button type="button" class="peta" title="Peta Pertamina: semua BPT" hidden>${PETA_SVG}<span>Peta</span></button>`;
	r.append(aksi);
	const tombol = aksi.querySelector(".peta");
	// Kembali: one button of its own at the top-left, on the map and on a twin alike. One level up: a twin to its MOR,
	// a MOR to Indonesia, and from the home level (Indonesia, a MOR user's region, a single BPT's twin) out of BPT Live,
	// to the previous Desk page or, opened directly, the Desk home (no route = /desk).
	// The twin's header bar moves right to make room for it (a style added to the twin's open shadow root on mount).
	const kembali = document.createElement("button");
	kembali.className = "kembali";
	kembali.type = "button";
	kembali.title = "Kembali";
	kembali.setAttribute("aria-label", "Kembali");
	kembali.innerHTML = KEMBALI_SVG;
	kembali.onclick = () => {
		if (busy) return;
		if (twin && sites.length >= 2) return keMap("mor");
		if (!twin && peta?.beranda()) return;
		frappe.get_prev_route().length ? history.back() : frappe.set_route();
	};
	r.append(kembali);
	const geser = () => {
		const st = document.createElement("style");
		// phones: the logo makes room for the BPT's name (the search and DATA CONTOH already hide); up to 900px the
		// clock would run past the bar's end
		st.textContent = ".top{left:78px}@media (max-width:760px){.top img{display:none}}@media (max-width:900px){.top .live{display:none}}";
		host.shadowRoot?.append(st);
	};

	const wait = (ms) => new Promise((ok) => setTimeout(ok, ms));
	const tenang = matchMedia("(prefers-reduced-motion: reduce)").matches;
	// the view behind the clouds: it zooms and blurs as the camera flies in, and the next one sharpens from there
	const kamera = (el, dalam, langsung) => {
		if (tenang || !el) return;
		el.style.transition = langsung ? "none" : "transform 1s cubic-bezier(.45,0,.2,1), filter .9s ease";
		el.style.transform = dalam ? "scale(1.08)" : "";
		el.style.filter = dalam ? "blur(5px)" : "";
	};
	// already covered (the first load): nothing to wait for
	const tutup = (view) =>
		awan.classList.contains("tutup") ? Promise.resolve() : (kamera(view, true), awan.classList.remove("lewat"), awan.classList.add("tutup"), wait(1000));
	const buka = async (view) => {
		// the new view only sharpens: no scale back from 1.08, which read as a zoom out before the twin's own dive in
		if (!tenang && view) {
			Object.assign(view.style, { transition: "none", transform: "", filter: "blur(5px)" });
			void view.offsetWidth;
			Object.assign(view.style, { transition: "filter .7s ease", filter: "" });
		}
		awan.classList.add("lewat");   // the mark and the white fade out together
		awan.classList.remove("tutup");
		await wait(700);
		awan.classList.remove("lewat");
	};
	const pesan = (t) => ((msg.textContent = t || ""), msg.classList.toggle("on", !!t));
	// the map's photos and height maps have loaded (peta.siap); ponytail: 15 s cap, so a stalled download never leaves the mark up
	const petaSiap = () => Promise.race([peta.siap, wait(15000)]);

	let sites = [], mor = null, terdaftar = [], twin = null, aktif = null, last = null, peta = null, busy = false, siap = null;
	const opsi = {
		assetBase: ASSET,   // no onBack: the twin drops its own ← button; Kembali is the controller's (above)
		onOpen: (doctype, name) => frappe.set_route("Form", doctype, name),
		onSearch: (q) =>
			frappe.xcall("bpt.api.find", { q }, "GET").then((hit) =>
				hit ? frappe.set_route("Form", hit.doctype, hit.name) : frappe.show_alert({ message: `Tidak ditemukan: ${frappe.utils.escape_html(String(q))}`, indicator: "orange" })
			),
	};
	const tampilTombol = () => (tombol.hidden = !(twin && sites.length >= 2));
	const kosong = (t) => {
		r.querySelector(".kosong")?.remove();
		if (!t) return;
		const d = document.createElement("div");
		d.className = "kosong";
		d.textContent = t;
		r.append(d);
	};
	// "Nonaktif" on a deactivated bengkel's twin (bpt.api.peta's `nonaktif`); twin.js is generated, so the badge is ours.
	// A map copy never carries it: it is not that bengkel
	const tandaNonaktif = (on) => {
		r.querySelector(".nonaktif")?.remove();
		if (!on) return;
		const d = document.createElement("div");
		d.className = "nonaktif";
		d.textContent = "Nonaktif";
		r.append(d);
	};

	// the weighing station's camera card (snapshot.kamera, bpt/kamera.py; station 12 on the default layout): the newest
	// panorama large, the others as thumbnails.
	// Every value through textContent; the image URL only from the snapshot (a private file Frappe serves to who may read
	// the retest). Hidden until a BPT has a camera photo; kept folded or open across refreshes.
	let kameraPilih = null, kameraLipat = false;
	const kartuKamera = (daftar) => {
		const ada = Array.isArray(daftar) && daftar.length;
		let k = r.querySelector(".kamera");
		if (!ada) return k?.remove();
		if (!k) {
			k = document.createElement("div");
			k.className = "kamera";
			k.innerHTML = `<div class="kep"><span class="titik"></span><span>KAMERA PENIMBANGAN · PERTA PAS</span><span class="n"></span></div>
				<div class="isi"><div class="gulir" title="Klik untuk memperbesar"><img class="foto" alt="Foto panorama tabung"></div><div class="ket"><div><div class="lbl">No. Seri (Kamera)</div><div class="seri"></div></div>
				<span class="chip"></span><div class="lbl prod"></div></div><div class="bawah"><span class="thumbs"></span>
				<button type="button" class="buka">Buka retest</button></div></div>`;
			k.querySelector(".kep").onclick = () => k.classList.toggle("lipat", (kameraLipat = !kameraLipat));
			r.append(k);
		}
		k.classList.toggle("lipat", kameraLipat);
		if (!daftar.some((x) => x.name === kameraPilih)) kameraPilih = daftar[0].name;
		const tulis = () => {
			const x = daftar.find((d) => d.name === kameraPilih) || daftar[0];
			k.querySelector(".n").textContent = `${daftar.length} foto terakhir`;
			const img = k.querySelector(".foto");
			if (img.getAttribute("src") !== x.foto_kamera) img.src = x.foto_kamera;
			img.onclick = () => {
				const b = document.createElement("div");
				b.className = "kamera-besar";
				b.innerHTML = `<div class="gulir"><img alt="Foto panorama tabung"></div><div class="t"></div>`;
				b.querySelector("img").src = x.foto_kamera;
				b.querySelector(".t").textContent = `${x.tabung} · No. Seri (Kamera) ${x.kamera_no_seri || "-"} · klik untuk menutup`;
				b.onclick = () => b.remove();
				r.append(b);
			};
			// a blank status is a read still being settled (bpt/baca_manual.py holds it until a result is final)
			const baca = !x.kamera_status;
			k.querySelector(".seri").textContent = baca ? "Membaca…" : x.kamera_no_seri || "tidak terbaca";
			const chip = k.querySelector(".chip");
			chip.textContent = baca ? "…" : x.kamera_status;
			chip.className = "chip " + (baca ? "" : x.kamera_status === "OK" ? "ok" : "ng");
			k.querySelector(".prod").textContent = `Produksi: ${baca ? "…" : x.kamera_produksi || "-"} · ${x.tabung} · ${String(x.waktu_baca || "").slice(11, 16)}`;
			k.querySelector(".buka").onclick = () => frappe.set_route("Form", "Retest Tabung", x.name);
			const th = k.querySelector(".thumbs");
			th.replaceChildren(
				...daftar.slice(0, 6).map((d) => {
					const t = document.createElement("img");
					t.className = "thumb" + (d.name === x.name ? " on" : "");
					t.alt = d.tabung;
					t.title = `${d.tabung} · ${d.kamera_no_seri || "-"}`;
					t.src = d.foto_kamera;
					t.onclick = () => ((kameraPilih = d.name), tulis());
					return t;
				})
			);
		};
		tulis();
	};

	// only BPTs this user may read (bpt.api.peta); a link or a move to another one stays where it is, without the server's 403
	const boleh = (pf) => sites.some((s) => s.name === pf);
	// show_alert renders HTML, and pf may come from the URL (?plant_floor=)
	const tolak = (pf) => frappe.show_alert({ message: `BPT tidak ditemukan: ${frappe.utils.escape_html(String(pf))}`, indicator: "orange" });

	// the open BPT rides in the URL (?plant_floor=, read back by tampil), so a refresh lands on it again instead of the
	// map (Abel 2026-11-10); the map takes it off
	const simpanUrl = (pf) => {
		const u = new URL(location.href);
		if (pf) u.searchParams.set("plant_floor", pf);
		else u.searchParams.delete("plant_floor");
		history.replaceState(history.state, "", u);
	};

	// one BPT at a time: dispose the old twin before mounting the next, so contexts never pile up
	async function masuk(pf) {
		if (busy || (twin && pf === aktif)) return;
		if (!boleh(pf)) return tolak(pf);
		busy = true;
		try {
			if (!twin && peta) {
				peta.dive(pf);
				await wait(450);
			}
			await tutup(twin ? host : petaHost);
			let snapshot;
			const salinan = sites.find((s) => s.name === pf && s.maya);
			try {
				snapshot = await frappe.xcall("bpt.api.twin_snapshot", { plant_floor: salinan ? salinan.maya : pf }, "GET");
				if (salinan) snapshot = salin(snapshot, salinan);
			} catch (e) {
				pesan("");
				return;           // Desk already showed the server's message; stay where we were
			}
			twin?.dispose();
			twin = null;
			peta?.pause();
			petaHost.style.display = "none";
			host.style.display = "";
			kembali.classList.remove("gelap");
			kosong("");
			// each BPT's simulated cylinders move their own way (seed from its name); scrolling out past the limit opens the map
			const seed = [...pf].reduce((h, ch) => (h * 31 + ch.charCodeAt(0)) | 0, 20261013);
			// a copy gets the default (19-station) twin whatever its initials spell
			twin = ((!salinan && TWIN_SENDIRI[snapshot.plant.kode]) || mount)(host, { ...opsi, snapshot, seed, onPeta: sites.length >= 2 ? keMap : undefined });   // its own intro is the dive from high above
			twin.pause();     // ...held under the logo, so the dive in starts the moment the logo goes
			geser();
			tandaNonaktif(!salinan && !!sites.find((s) => s.name === pf)?.nonaktif);
			kameraPilih = null;
			kartuKamera(salinan ? null : snapshot.kamera);   // a map copy is not that BPT: no photos
			aktif = last = snapshot.plant.name;
			simpanUrl(pf);
			dulukan(sumberAktif());
			tampilTombol();
		} finally {
			busy = false;     // free as soon as the clouds start to part: a tap during the reveal counts
			twin?.resume();
			await buka(twin ? host : petaHost);
		}
	}

	// ke: true (Asisten) the home level at once; "mor" (Kembali) the BPT's MOR, pulling back from its pin; else (Peta) from
	// its pin all the way back to the home level
	async function keMap(ke) {
		if (busy || !twin || sites.length < 2) return;
		busy = true;
		try {
			twin.perintah({ aksi: "zoom_keluar", kali: 5 });
			await wait(350);
			await tutup(host);
			twin.dispose();
			twin = null;
			aktif = null;
			simpanUrl(null);
			tandaNonaktif(false);
			kartuKamera(null);
			r.querySelector(".kamera-besar")?.remove();
			host.style.display = "none";
			petaHost.style.display = "";
			kembali.classList.add("gelap");
			if (!peta) peta = mountPeta(petaHost, { sites, mor, assetBase: ASSET, onEnter: masuk, terdaftar });
			peta.show(ke === true ? null : last, ke === "mor");
			tampilTombol();
			await petaSiap();     // the first time from a twin, the map loads under the mark
			await wait(60);
		} finally {
			busy = false;     // free as soon as the clouds start to part: a tap during the reveal counts
			await buka(twin ? host : petaHost);
		}
	}
	tombol.onclick = keMap;

	async function petaAwal() {
		host.style.display = "none";
		petaHost.style.display = "";
		kembali.classList.add("gelap");
		peta = mountPeta(petaHost, { sites, mor, assetBase: ASSET, onEnter: masuk, terdaftar });
		peta.show(null);
		tampilTombol();
		await petaSiap();
		await buka(petaHost);
	}

	// "Data per HH:MM" badge, on the on-prem copy only (bpt.api.status_salinan answers null elsewhere). Polled every
	// 60 s while the page shows; leaving it (jeda) clears the interval and removes the badge, so coming back never stacks
	// intervals. A failed poll is silent (no dialog on a kept screen): the badge stays as it was, or never appears.
	let lencana = null, denyut = null, putaran = 0;  // putaran: a poll answering after jeda() is ignored
	const pasangLencana = (d) => {
		if (!d || typeof d !== "object") return lencana?.remove(), (lencana = null);
		if (!lencana) {
			lencana = document.createElement("div");
			r.append(lencana);
		}
		const tunda = d.jeda_menit > 10;
		lencana.className = "data-per" + (tunda || !d.data_per ? " peringatan" : "");
		lencana.textContent = !d.data_per ? "Data belum tersedia" : tunda ? `Data tertunda · Data per ${d.data_per}` : `Data per ${d.data_per}`;
	};
	const segarLencana = () => {
		const ini = putaran;
		frappe.call({ method: "bpt.api.status_salinan", type: "GET", silent: true, freeze: false, callback: (x) => ini === putaran && denyut && pasangLencana(x?.message), error: () => {} });
	};
	const mulaiLencana = () => {
		if (denyut) return;
		denyut = setInterval(segarLencana, 60000);
		segarLencana();
	};
	const hentiLencana = () => {
		putaran++;
		clearInterval(denyut);
		denyut = null;
		lencana?.remove();
		lencana = null;
	};

	// live refresh: bpt publishes "bpt_twin" to a plant floor's room after every relevant commit
	// a map copy has no room of its own: it follows its template's (`maya`), refetched and scaled like on entry, so every
	// BPT on the map counts up while Retest Demo runs, not only the sample ones (Abel 2026-11-10, on PT RAKKA ABADI JAYA)
	const salinanAktif = () => sites.find((s) => s.name === aktif && s.maya);
	const sumberAktif = () => salinanAktif()?.maya || aktif;
	const segarTwin = frappe.utils.debounce(() => {
		const pf = aktif, salinan = salinanAktif();
		if (pf)
			frappe.xcall("bpt.api.twin_snapshot", { plant_floor: salinan ? salinan.maya : pf }, "GET")
				.then((s) => pf === aktif && (twin?.update(salinan ? salin(s, salinan) : s), kartuKamera(salinan ? null : s.kamera)));
	}, 400);
	// the map hears every BPT: Retest Demo's "Semua" sends ~2 events a second, which a debounce would either follow with
	// ~2 api.peta calls a second or (longer) never fire at all; so at most one refetch every 3 s
	let petaNanti = null;
	const segarPeta = () => {
		if (petaNanti) return;
		petaNanti = setTimeout(() => {
			petaNanti = null;
			frappe.xcall("bpt.api.peta", {}, "GET").then((d) => ((sites = denganSalinan(d.sites || [], mor, terdaftar)), peta?.update(sites)));
		}, 3000);
	};
	frappe.realtime.on("bpt_twin", (m) => {
		if (!m) return;
		if (twin && m.plant_floor === sumberAktif()) segarTwin();
		else if (!twin && peta) segarPeta();
	});
	// every visible BPT's room (not the copies': no Plant Floor). Frappe drops a doc_subscribe within 1 s of the last one,
	// so they go out one per 1.1 s from a queue, the open BPT first: with 32 BPTs a fixed order reached the open one
	// only after up to 70 s and its twin never counted up meanwhile (Abel 2026-11-10). A dropped call is simply sent
	// again on the next tick (open_docs holds only the rooms really joined)
	let antri = [], pompa = null;
	const masukRoom = (n) => frappe.realtime.open_docs?.has(`Plant Floor:${n}`);
	const jalanAntri = () => {
		if (pompa) return;
		const tick = () => {
			antri = antri.filter((n) => !masukRoom(n));
			if (!antri.length) return clearInterval(pompa), (pompa = null);
			frappe.realtime.doc_subscribe("Plant Floor", antri[0]);
		};
		pompa = setInterval(tick, 1100);
		tick();
	};
	const dulukan = (pf) => {
		if (!pf || masukRoom(pf) || !sites.some((s) => s.name === pf && !s.maya)) return;
		antri = [pf, ...antri.filter((n) => n !== pf)];
		jalanAntri();
	};
	const langganan = (dulu) => {
		antri = sites.filter((s) => !s.maya).map((s) => s.name);
		jalanAntri();
		dulukan(dulu);
	};
	// a reconnect (socket.io restart, sleep, network blip) gives a new socket with no rooms, while Frappe's open_docs still
	// says subscribed and skips doc_subscribe: the twin stopped updating until a refresh (Abel 2026-11-06). So on every
	// reconnect forget our rooms, join them again and refetch what changed meanwhile
	// (the first connect too: joining a room twice is harmless)
	frappe.realtime.on("connect", () => {
		sites.filter((s) => !s.maya).forEach((s) => frappe.realtime.open_docs?.delete(`Plant Floor:${s.name}`));
		langganan(aktif);
		if (twin) segarTwin();
		else if (peta) segarPeta();
	});
	// socket.io never retries a connect its server refused, and Frappe's realtime refuses one whenever its auth fetch to the
	// web server fails (a busy dev server: "Unauthorized: TypeError: fetch failed"), so the page stayed dead until a refresh
	let ulang = null;
	frappe.realtime.on("connect_error", () => {
		if (ulang) return;
		ulang = setTimeout(() => {
			ulang = null;
			const s = frappe.realtime.socket;
			if (s && !s.connected) s.connect();
		}, 10000);
	});

	// Asisten's map moves: {aksi: "peta"} the home level (Indonesia or a MOR user's region), {aksi: "mor", mor} into a MOR
	async function gerakPeta({ aksi, mor: m }) {
		const alert = (message) => frappe.show_alert({ message, indicator: "orange" });
		if (sites.length < 2) return alert("Peta hanya untuk lebih dari satu BPT");
		m = +m;
		if (aksi === "mor" && (!m || (mor && m !== +mor))) return alert(`MOR tidak ditemukan: ${m || "-"}`);   // the current view stays
		if (twin) await keMap(true);
		if (!peta) return;
		if (aksi === "mor") peta.keMor(m);
		else peta.beranda();
	}

	// Asisten BPT moves the camera through bpt.live.twin: commands queue, and wait for (or trigger) the right BPT
	let antre = Promise.resolve();
	const proxy = {
		perintah(cmd = {}) {
			const { bpt: pf, ...rest } = cmd;
			if (rest.aksi === "peta" || rest.aksi === "mor") {
				antre = antre.then(async () => {
					await siap;
					while (busy) await wait(100);
					return gerakPeta(rest);
				});
				return true;
			}
			if (twin && !busy && (!pf || pf === aktif)) return twin.perintah(rest);
			antre = antre.then(async () => {
				await siap;
				while (busy) await wait(100);
				const tujuan = pf || (twin ? aktif : last || sites[0]?.name);
				if (tujuan && !boleh(tujuan)) return tolak(tujuan);     // not this user's BPT: the current view stays as it is
				if (tujuan && tujuan !== aktif) await masuk(tujuan);
				return twin?.perintah(rest);
			});
			return true;
		},
		// where a move without `bpt` runs (as above): the Asisten names and counts that BPT's stations (bpt.asisten.tanya
		// `terbuka`); a map copy has its template's stations
		terbuka() {
			const n = twin ? aktif : last || sites[0]?.name;
			return sites.find((s) => s.name === n)?.maya || n || "";
		},
	};
	bpt.live.twin = proxy;

	return {
		tampil(ro) {
			bpt.live.twin = proxy;
			mulaiLencana();
			const pf = ro?.plant_floor;
			if (!siap) {
				// the first view loads under the same mark as a dive into a BPT (Jesse 2026-10-22); masuk and petaAwal open it
				awan.classList.add("tutup");
				siap = frappe.xcall("bpt.api.peta", {}, "GET").then((d) => {
					mor = d.mor || null;
					terdaftar = d.terdaftar || [];
					sites = denganSalinan(d.sites || [], mor, terdaftar);
					langganan(pf);
					if (pf && boleh(pf)) return masuk(pf);
					if (pf) tolak(pf);          // a link to someone else's BPT: their own view instead, not a blank page
					if (sites.length >= 2) return petaAwal();
					if (sites.length) return masuk(sites[0].name);
					host.style.display = "none";
					kosong("Belum ada BPT yang bisa Anda lihat.");
				});
				// no BPT, or bpt.api.peta failed (Desk shows its message): never leave the mark up
				siap.finally(() => awan.classList.contains("tutup") && buka()).catch(() => {});
				return siap;
			}
			return siap.then(() => {
				if (pf && pf !== aktif) return masuk(pf);
				twin ? twin.resume() : peta?.resume();
			});
		},
		jeda() {
			hentiLencana();
			twin?.pause();
			peta?.pause();
		},
	};
};
