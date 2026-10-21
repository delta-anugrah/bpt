// Loaded on demand by the BPT Live page (frappe.require("bpt_live.bundle.js")); three.js is bundled from this app's node_modules.
import { mount } from "./bpt_live/twin.js";
import { mount as mount14 } from "./bpt_live/twin14.js";
import { mountPeta } from "./bpt_live/peta.js";

frappe.provide("bpt.live");
// BPTs that keep the 14-station twin (tools/port_twin14.py), by BPT code; the rest get the 18-station one (Jesse 2026-10-21)
const TWIN_14 = new Set(["SMD"]);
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
/* Beranda: its own card at the top-left, the height of the headers beside it (the twin's bar, the map's header) */
.rumah{position:absolute;top:12px;left:16px;width:54px;height:54px;display:grid;place-items:center;pointer-events:auto;cursor:pointer;
  border:1px solid rgb(15 23 42/.08);border-radius:14px;background:#fff;color:#0f1b33;box-shadow:0 4px 16px rgb(15 23 42/.12);transition:opacity .2s,background .15s}
.rumah:hover{background:#eef3fc;color:#0455b5}
.rumah svg{width:22px;height:22px}
.awan.tutup ~ .rumah,.awan.lewat ~ .rumah{opacity:0;pointer-events:none}
/* the pill at the bottom: Peta, on a twin when there are 2+ BPTs */
.aksi{position:absolute;left:50%;bottom:20px;transform:translateX(-50%);display:flex;gap:8px;pointer-events:auto;transition:opacity .2s}
.awan.tutup ~ .aksi,.awan.lewat ~ .aksi{opacity:0;pointer-events:none}
.aksi button{display:flex;align-items:center;gap:8px;height:40px;padding:0 16px;
  border:0;border-radius:999px;background:#fff;color:#0f1b33;font:600 13px var(--font-stack, Inter, system-ui, sans-serif);cursor:pointer;
  box-shadow:0 6px 24px rgba(20,40,90,.16),0 1px 3px rgba(20,40,90,.1)}
.aksi button:hover{background:#eef3fc;color:#0455b5}
.aksi button[hidden]{display:none}
.aksi svg{width:18px;height:18px}
.kosong{position:absolute;inset:0;display:grid;place-items:center;color:#5d6b85;font-size:14px;pointer-events:auto;background:#eef2fa}`;
const BERANDA_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="M3 11l9-7 9 7"/><path d="M5 10v10h5v-6h4v6h5V10"/></svg>';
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
	const r = ui.attachShadow({ mode: "open" });
	r.innerHTML = `<style>${AWAN_CSS}</style><div class="awan"><div class="layar"></div><div class="logo"></div><div class="muat"></div><div class="msg"></div></div>`;
	const awan = r.querySelector(".awan"), msg = r.querySelector(".msg");
	const aksi = document.createElement("div");
	aksi.className = "aksi";
	aksi.innerHTML = `<button type="button" class="peta" title="Peta Pertamina: semua BPT" hidden>${PETA_SVG}<span>Peta</span></button>`;
	r.append(aksi);
	const tombol = aksi.querySelector(".peta");
	// Beranda: one button of its own at the top-left, on the map and on a twin alike. It goes straight to the main map
	// (Indonesia, or a MOR user's region) from a twin or a MOR, and from there to the Desk home (no route = /desk).
	// The twin's header bar moves right to make room for it (a style added to the twin's open shadow root on mount).
	const rumah = document.createElement("button");
	rumah.className = "rumah";
	rumah.type = "button";
	rumah.title = "Beranda";
	rumah.setAttribute("aria-label", "Beranda");
	rumah.innerHTML = BERANDA_SVG;
	rumah.onclick = () => {
		if (busy) return;
		if (twin && sites.length >= 2) return keMap(true);
		if (!twin && peta?.beranda()) return;
		frappe.set_route();
	};
	r.append(rumah);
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
	const tutup = (view) => (kamera(view, true), awan.classList.remove("lewat"), awan.classList.add("tutup"), wait(1000));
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

	let sites = [], mor = null, twin = null, aktif = null, last = null, peta = null, busy = false, siap = null;
	const opsi = {
		assetBase: ASSET,   // no onBack: the twin drops its own ← button; Beranda is the controller's (below)
		onOpen: (doctype, name) => frappe.set_route("Form", doctype, name),
		onSearch: (q) =>
			frappe.xcall("bpt.api.find", { q }, "GET").then((hit) =>
				hit ? frappe.set_route("Form", hit.doctype, hit.name) : frappe.show_alert({ message: `Tidak ditemukan: ${q}`, indicator: "orange" })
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

	// only BPTs this user may read (bpt.api.peta); a link or a move to another one stays where it is, without the server's 403
	const boleh = (pf) => sites.some((s) => s.name === pf);
	const tolak = (pf) => frappe.show_alert({ message: `BPT tidak ditemukan: ${pf}`, indicator: "orange" });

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
			try {
				snapshot = await frappe.xcall("bpt.api.twin_snapshot", { plant_floor: pf }, "GET");
			} catch (e) {
				pesan("");
				return;           // Desk already showed the server's message; stay where we were
			}
			twin?.dispose();
			twin = null;
			peta?.pause();
			petaHost.style.display = "none";
			host.style.display = "";
			kosong("");
			// each BPT's simulated cylinders move their own way (seed from its name); scrolling out past the limit opens the map
			const seed = [...pf].reduce((h, ch) => (h * 31 + ch.charCodeAt(0)) | 0, 20261013);
			twin = (TWIN_14.has(snapshot.plant.kode) ? mount14 : mount)(host, { ...opsi, snapshot, seed, onPeta: sites.length >= 2 ? keMap : undefined });   // its own intro is the dive from high above
			twin.pause();     // ...held under the logo, so the dive in starts the moment the logo goes
			geser();
			aktif = last = snapshot.plant.name;
			tampilTombol();
		} finally {
			busy = false;     // free as soon as the clouds start to part: a tap during the reveal counts
			twin?.resume();
			await buka(twin ? host : petaHost);
		}
	}

	// langsung (Beranda): open on the home level, not on the BPT's MOR pulling back
	async function keMap(langsung) {
		if (busy || !twin || sites.length < 2) return;
		busy = true;
		try {
			twin.perintah({ aksi: "zoom_keluar", kali: 5 });
			await wait(350);
			await tutup(host);
			twin.dispose();
			twin = null;
			aktif = null;
			host.style.display = "none";
			petaHost.style.display = "";
			if (!peta) peta = mountPeta(petaHost, { sites, mor, assetBase: ASSET, onEnter: masuk });
			peta.show(langsung === true ? null : last);
			tampilTombol();
			await wait(60);
		} finally {
			busy = false;     // free as soon as the clouds start to part: a tap during the reveal counts
			await buka(twin ? host : petaHost);
		}
	}
	tombol.onclick = keMap;

	function petaAwal() {
		host.style.display = "none";
		petaHost.style.display = "";
		peta = mountPeta(petaHost, { sites, mor, assetBase: ASSET, onEnter: masuk });
		peta.show(null);
		tampilTombol();
	}

	// live refresh: bpt publishes "bpt_twin" to a plant floor's room after every relevant commit
	const segarTwin = frappe.utils.debounce(() => {
		const pf = aktif;
		if (pf) frappe.xcall("bpt.api.twin_snapshot", { plant_floor: pf }, "GET").then((s) => pf === aktif && twin?.update(s));
	}, 400);
	const segarPeta = frappe.utils.debounce(
		() => frappe.xcall("bpt.api.peta", {}, "GET").then((d) => ((sites = d.sites || []), peta?.update(sites))),
		400
	);
	frappe.realtime.on("bpt_twin", (m) => {
		if (!m) return;
		if (twin && m.plant_floor === aktif) segarTwin();
		else if (!twin && peta) segarPeta();
	});
	// every visible BPT's room once; subscribe calls are throttled (1/s), so each goes out twice, 1.1 s apart
	const langganan = () =>
		sites.forEach((s, i) =>
			[0, 1].forEach((n) => setTimeout(() => frappe.realtime.doc_subscribe("Plant Floor", s.name), (2 * i + n) * 1100))
		);

	// Asisten BPT moves the camera through bpt.live.twin: commands queue, and wait for (or trigger) the right BPT
	let antre = Promise.resolve();
	const proxy = {
		perintah(cmd = {}) {
			const { bpt: pf, ...rest } = cmd;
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
	};
	bpt.live.twin = proxy;

	return {
		tampil(ro) {
			bpt.live.twin = proxy;
			const pf = ro?.plant_floor;
			if (!siap) {
				siap = frappe.xcall("bpt.api.peta", {}, "GET").then((d) => {
					sites = d.sites || [];
					mor = d.mor || null;
					langganan();
					if (pf && boleh(pf)) return masuk(pf);
					if (pf) tolak(pf);          // a link to someone else's BPT: their own view instead, not a blank page
					if (sites.length >= 2) return petaAwal();
					if (sites.length) return masuk(sites[0].name);
					host.style.display = "none";
					kosong("Belum ada BPT yang bisa Anda lihat.");
				});
				return siap;
			}
			return siap.then(() => {
				if (pf && pf !== aktif) return masuk(pf);
				twin ? twin.resume() : peta?.resume();
			});
		},
		jeda() {
			twin?.pause();
			peta?.pause();
		},
	};
};
