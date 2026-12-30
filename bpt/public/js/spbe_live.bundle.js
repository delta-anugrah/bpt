// Loaded on demand by the SPBE Live page (frappe.require("spbe_live.bundle.js")); three.js is bundled from this app's node_modules.
// The SPBEs are the SPBE Plant Floors the user may read (Frappe's own permissions and User Permissions scope the list:
// Pertamina every SPBE, a MOR user its MOR's, an SPBE's owner and operator their own). Only the name, code, city and map
// position reach the page; everything moving in the twin is a simulation of PERTA PAS's proposal (twin_spbe.js), except
// the trucks of an SPBE with real gate data (`umpan`, bpt.spbe_live.DATA_ASLI).
// Like BPT Live it opens on the map of Indonesia (BPT Live's peta.js, its figures off), or straight in the twin for a user
// with one SPBE (Abel 2026-12-27; the map always, until then); a pin dives into that SPBE's twin, Kembali goes back up. Calls are silent: an error is one line on the page,
// never a dialog (a kept screen).
import { mount } from "./spbe_live/twin_spbe.js";
import { mountPeta } from "./bpt_live/peta.js";
import { AWAN_CSS, AWAN_HTML } from "./bpt_live/awan.js";

frappe.provide("bpt.spbe_live");
// an SPBE with a site of its own, by its code (like BPT Live's TWIN_SENDIRI): SPBE Ujung Berung (Abel 2026-12-20); every
// other SPBE gets the standard site. `?tata=ujb` shows that site on any SPBE, to preview it where none has that code
const TATA_SPBE = { UJBS: "ujb" };
// The cloud's site code isn't settled (UJB is the BPT's), so the name decides too: SPBE Live lists SPBE sites only
const tataDari = (s) =>
	new URLSearchParams(location.search).get("tata") || TATA_SPBE[s.bpt_kode] || (/UJUNG\s*BERUNG/i.test(s.name) ? "ujb" : "");
// the sim's seed from the SPBE's name, so each SPBE runs its own (and the same one every time)
const acak = (nama) => [...nama].reduce((h, ch) => (h * 31 + ch.charCodeAt(0)) | 0, 20261130) >>> 0;
const KEMBALI_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"><path d="m12 19-7-7 7-7"/><path d="M19 12H5"/></svg>';
const MENU_SVG = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 6h16M4 12h16M4 18h16"/></svg>';
// BPT Live's Kembali card (bpt_live.bundle.js): white over a twin, frosted glass over the map
const CSS = `.kembali{position:absolute;top:12px;left:16px;width:54px;height:54px;display:grid;place-items:center;pointer-events:auto;cursor:pointer;
  border:1px solid rgb(15 23 42/.08);border-radius:14px;background:#fff;color:#0f1b33;box-shadow:0 4px 16px rgb(15 23 42/.12);transition:background .15s}
.kembali:hover{background:#eef3fc;color:#0455b5}
.kembali.gelap{background:rgb(255 255 255/.45);-webkit-backdrop-filter:blur(18px) saturate(1.6);backdrop-filter:blur(18px) saturate(1.6);
  border-color:transparent;box-shadow:0 10px 30px rgb(2 10 13/.32)}
.kembali svg{width:22px;height:22px}
.kembali[hidden]{display:none}
.buka-menu{top:auto;bottom:72px}
@media (min-width:768px){.buka-menu{display:none}}
.sim{position:absolute;bottom:16px;left:50%;transform:translateX(-50%);display:flex;gap:8px;align-items:center;pointer-events:auto;
  font:13px var(--font-stack, Inter, system-ui, sans-serif);color:#0f1b33}
.sim[hidden],.sim .menu[hidden],.sim .ket:empty{display:none}
.sim button{border:1px solid rgb(15 23 42/.12);border-radius:10px;background:#fff;color:#0455b5;padding:8px 14px;font:600 13px inherit;font-family:inherit;
  cursor:pointer;box-shadow:0 4px 16px rgb(15 23 42/.12)}
.sim button:hover{background:#eef3fc}
.sim button:disabled{opacity:.55;cursor:default}
.sim .hapus{color:#b42318}
.sim .bpt-ikon{vertical-align:-3px;margin-right:6px}
.sim .grup{position:relative}
.sim .menu{position:absolute;bottom:calc(100% + 6px);left:0;display:flex;flex-direction:column;gap:4px;min-width:150px}
.sim .ket{background:rgb(255 255 255/.92);border-radius:8px;padding:6px 10px;box-shadow:0 4px 16px rgb(15 23 42/.12);max-width:320px}`;
const SIM_HTML = `<div class="sim" hidden><div class="grup"><button type="button" class="buat">Simulasi truk</button>
  <div class="menu" hidden><button type="button" data-flow="RECEIVING">Truk bongkar</button><button type="button" data-flow="DISPATCH">Truk muat</button></div></div>
  <button type="button" class="hapus">Hapus data simulasi</button><span class="ket" role="status"></span></div>`;

// one call without Frappe's request layer: an error never becomes a dialog (a kept screen); the refusal's own text
// (e.g. "Maksimal 5 truk simulasi di dalam.") comes back as the Error's message, shown with textContent
async function minta(metode, args, post) {
	const r = await fetch(`/api/method/${metode}` + (post ? "" : "?" + new URLSearchParams(args)), {
		method: post ? "POST" : "GET",
		credentials: "same-origin",
		headers: { Accept: "application/json", "X-Frappe-CSRF-Token": frappe.csrf_token, ...(post ? { "Content-Type": "application/json" } : {}) },
		body: post ? JSON.stringify(args) : undefined,
	});
	const j = await r.json().catch(() => ({}));
	if (r.ok) return j.message;
	let teks = "Gagal, coba lagi.";
	try {
		const m = JSON.parse(j._server_messages || "[]")[0];
		if (m) teks = JSON.parse(m).message || teks;
	} catch (e) {
		/* the fixed text stays */
	}
	throw new Error(teks);
}

// real trucks (Abel 2026-12-21, spec 2026-12-21-spbe-foto-gate-twin): the twin of an SPBE in spbe_live.DATA_ASLI draws
// only its gate visits, read from bpt.spbe_live.kunjungan every 30 s and on each `bpt_spbe` event of its gate row's
// doc room, from the last cursor. Who may (`bisa_simulasi`) gets the Simulasi buttons. Stops for good when the SPBE
// has no real data.
function umpan(kode, tw, sim) {
	let kursor = "", mati = false, sibuk = false, lagi = false, jam = null, coba = null, aktif = false;
	const simId = new Set();
	const ket = sim.querySelector(".ket"), menu = sim.querySelector(".menu");
	const pesan = (t) => (ket.textContent = t || "");
	async function muat(penuh = false) {
		if (mati || !aktif) return;
		if (sibuk) {
			lagi = lagi === "penuh" || penuh ? "penuh" : true; // once this one is back
			return;
		}
		sibuk = true;
		try {
			const pn = penuh || !kursor;
			const d = await minta("bpt.spbe_live.kunjungan", pn ? { spbe: kode } : { spbe: kode, sejak: kursor });
			if (mati || !d) return;
			tw.dataAsli(d.data_asli);
			if (!d.data_asli) return henti();
			tw.kunjungan(d.kunjungan, pn);
			if (pn) simId.clear();
			for (const v of d.kunjungan) v.simulasi ? simId.add(v.id) : simId.delete(v.id);
			kursor = d.kursor || "";
			sim.hidden = !d.bisa_simulasi;
		} catch (e) {
			console.warn("SPBE Live (kunjungan):", e.message); // the next poll tries again
		} finally {
			sibuk = false;
			if (lagi && !mati) {
				const p = lagi === "penuh";
				lagi = false;
				muat(p);
			}
		}
	}
	const segar = (e) => e && e.spbe === kode && !e.kejadian && muat(); // a gate event moves no truck
	// Frappe drops a doc_subscribe within 1 s of the last one, so try again until the room is really joined (Data Kendaraan's)
	const masuk = () => {
		clearInterval(coba);
		const tick = () => {
			if (mati || !aktif || frappe.realtime.open_docs?.has(`SPBE:${kode}`)) return clearInterval(coba);
			frappe.realtime.doc_subscribe("SPBE", kode);
		};
		coba = setInterval(tick, 1100);
		tick();
	};
	const sambung = () => {
		frappe.realtime.open_docs?.delete(`SPBE:${kode}`);
		masuk();
		muat();
	};
	function lanjut() {
		if (mati || aktif) return; // never a second set of listeners
		aktif = true;
		frappe.realtime.on("bpt_spbe", segar);
		frappe.realtime.on("connect", sambung);
		masuk();
		clearInterval(jam);
		jam = setInterval(() => muat(), 30000);
		muat();
	}
	function jeda() {
		aktif = false;
		clearInterval(jam);
		clearInterval(coba);
		frappe.realtime.off("bpt_spbe", segar);
		frappe.realtime.off("connect", sambung);
		frappe.realtime.doc_unsubscribe("SPBE", kode);
	}
	function henti() {
		if (mati) return;
		jeda();
		mati = true;
		sim.hidden = true;
		pesan("");
	}
	// the buttons: a menu of the two trucks, then the delete with its count
	const tulis = async (metode, args) => {
		for (const b of sim.querySelectorAll("button")) b.disabled = true;
		try {
			return await minta(metode, args, true);
		} catch (e) {
			pesan(e.message);
			return null;
		} finally {
			for (const b of sim.querySelectorAll("button")) b.disabled = false;
		}
	};
	sim.querySelector(".buat").onclick = () => (menu.hidden = !menu.hidden);
	for (const b of menu.querySelectorAll("button"))
		b.onclick = async () => {
			menu.hidden = true;
			pesan("");
			const r = await tulis("bpt.spbe_live.simulasi", { spbe: kode, flow: b.dataset.flow });
			if (r) {
				pesan(`${b.textContent} simulasi dibuat, menuju gate.`);
				muat();
			}
		};
	sim.querySelector(".hapus").onclick = () => {
		menu.hidden = true;
		const n = simId.size;
		frappe.confirm(
			n ? `Hapus ${n} kunjungan simulasi di SPBE ini? Truk simulasi yang masih di dalam akan keluar.` : "Hapus semua data simulasi di SPBE ini?",
			async () => {
				const r = await tulis("bpt.spbe_live.hapus_simulasi", { spbe: kode });
				if (r) {
					pesan(`${r.dihapus} kunjungan simulasi dihapus.`);
					muat(true); // a deleted visit is missing from a full read: its truck drives out
				}
			}
		);
	};
	lanjut();
	return { jeda, lanjut, henti };
}

bpt.spbe_live.halaman = (host) => {
	const ASSET = "/assets/bpt/images/";
	// the map and the Kembali overlay are .spbe-live-host siblings, so the page's fit() places them too
	const sibling = (z) => {
		const el = document.createElement("div");
		el.className = "spbe-live-host";
		if (z) el.style.zIndex = z;
		host.parentNode.append(el);
		return el;
	};
	const petaHost = sibling(), ui = sibling(6);
	petaHost.style.display = "none";
	ui.style.pointerEvents = "none";
	const r = ui.attachShadow({ mode: "open" });
	// the first view loads under BPT Live's PERTA PAS mark: the map is lifted only once its photos are drawn (peta.siap)
	r.innerHTML = `<style>${AWAN_CSS}${CSS}</style>${AWAN_HTML}${SIM_HTML}`;
	bpt.ikon.pasang(r, ".sim button");
	const simEl = r.querySelector(".sim");
	const awan = r.querySelector(".awan");
	const wait = (ms) => new Promise((ok) => setTimeout(ok, ms));
	const buka = async () => {
		awan.classList.add("lewat");
		awan.classList.remove("tutup");
		await wait(700);
		awan.classList.remove("lewat");
	};
	// already covered (the first load): nothing to wait for
	const tutup = () =>
		awan.classList.contains("tutup") ? Promise.resolve() : (awan.classList.remove("lewat"), awan.classList.add("tutup"), wait(1000));
	// a switch between the map and a twin goes under the mark too, as on BPT Live (Abel 2026-12-01: "supaya smooth")
	async function lewatAwan(fn) {
		if (sibuk) return;
		sibuk = true;
		try {
			await tutup();
			fn();
			await wait(60);
		} finally {
			sibuk = false;
			await buka();
		}
	}
	const kembali = document.createElement("button");
	Object.assign(kembali, { type: "button", className: "kembali gelap", title: "Kembali", innerHTML: KEMBALI_SVG });
	kembali.setAttribute("aria-label", "Kembali");
	kembali.hidden = true;
	r.append(kembali);
	// a phone: Desk folds its sidebar away and this page has no page head to open it from
	const menuDesk = document.createElement("button");
	Object.assign(menuDesk, { type: "button", className: "kembali buka-menu", title: "Menu", innerHTML: MENU_SVG });
	menuDesk.setAttribute("aria-label", "Menu");
	menuDesk.onclick = () => {
		frappe.app.sidebar.set_height();
		frappe.app.sidebar.toggle_width();
		frappe.app.sidebar.prevent_scroll();
	};
	r.append(menuDesk);

	let twin = null, peta = null, daftar = null, aktif = null, sibuk = false, siap = null, feed = null;
	const lepasFeed = () => {
		feed?.henti();
		feed = null;
		simEl.hidden = true;
	};
	const pesan = (teks) => {
		lepasFeed();
		twin?.dispose();
		twin = bpt.spbe_live.twin = null;
		petaHost.style.display = "none";
		host.style.display = "";
		kembali.hidden = true;
		const root = host.shadowRoot || host.attachShadow({ mode: "open" });
		root.innerHTML = `<style>:host{display:flex;align-items:center;justify-content:center;background:#eef2fa;color:#6b7a99;font:14px var(--font-stack, Inter, system-ui, sans-serif)}</style><div></div>`;
		root.querySelector("div").textContent = teks;
	};
	const situs = () =>
		daftar.map((s) => ({
			name: s.name,
			kode: s.bpt_kode || "",
			area: [s.bpt_kota, s.bpt_wilayah].filter(Boolean).join(", "),
			mor: s.bpt_mor ? +String(s.bpt_mor).split(" ").pop() : null,
			lintang: s.bpt_lintang || null,
			bujur: s.bpt_bujur || null,
			nonaktif: !!s.nonaktif,
			date_label: "",
		}));
	// a Pertamina MOR user starts in (and stays in) its region, as on BPT Live; the list itself is already scoped to it
	const morSaya = () => {
		if (!frappe.user.has_role("Pertamina MOR") || frappe.user.has_role("Pertamina")) return null;
		const m = new Set(situs().map((s) => s.mor).filter(Boolean));
		return m.size === 1 ? [...m][0] : null;
	};
	function keTwin(nama) {
		const s = daftar.find((x) => x.name === nama) || daftar[0];
		peta?.pause();
		petaHost.style.display = "none";
		host.style.display = "";
		if (twin && s.name === aktif) return twin.resume(), feed?.lanjut();
		lepasFeed();
		twin?.dispose();
		aktif = s.name;
		twin = mount(host, {
			assetBase: ASSET,
			nama: s.name,
			kode: s.bpt_kode || "",
			kota: s.bpt_kota || "",
			tata: tataDari(s),
			seed: acak(s.name),
			situs: daftar.map((x) => ({ name: x.name, label: x.name })),
			onPilih: (n) => lewatAwan(() => keTwin(n)),
		});
		host.shadowRoot.append(Object.assign(document.createElement("style"), { textContent: ".top{left:78px}" })); // beside Kembali
		bpt.spbe_live.twin = twin; // the open twin, for tools/spbe_live_desk.mjs
		// its gate row is named by the site's code (UJBS); the server answers data_asli false for any other SPBE
		if (s.bpt_kode) feed = umpan(s.bpt_kode, twin, simEl);
		kembali.classList.remove("gelap");
		kembali.hidden = false;
	}
	function keMap() {
		const dari = aktif;
		lepasFeed();
		twin?.dispose();
		twin = bpt.spbe_live.twin = null;
		aktif = null;
		host.style.display = "none";
		petaHost.style.display = "";
		if (!peta) peta = mountPeta(petaHost, { sites: situs(), mor: morSaya(), assetBase: ASSET, onEnter: masuk, terdaftar: [], jenis: "SPBE", angka: false });
		peta.show(dari, true);
		kembali.classList.add("gelap");
		kembali.hidden = false;
	}
	// a pin: the camera dives toward it, the mark covers the switch, the twin comes up as the mark fades (BPT Live's masuk)
	async function masuk(nama) {
		if (sibuk) return;
		sibuk = true;
		try {
			peta?.dive(nama);
			await wait(450);
			await tutup();
			keTwin(nama);
			await wait(60);
		} finally {
			sibuk = false;
			await buka();
		}
	}
	// one level up: a twin to the map, a MOR to Indonesia, and from the home level out of SPBE Live (the previous Desk page)
	// Presses are queued, one level each, as on BPT Live (Abel 2026-12-01): a press during the dive or the flight home was
	// dropped or restarted the flight. Opened directly (no previous Desk page), the Desk home.
	let naik = 0;
	const satuNaik = async () => {
		while (sibuk) await wait(80);
		if (twin && daftar.length > 1) return lewatAwan(keMap); // one SPBE has no map: out, as from the home level
		const terbang = peta?.beranda();
		if (terbang) return terbang;
		naik = 0;
		frappe.get_prev_route().length ? window.history.back() : frappe.set_route();
	};
	kembali.onclick = async () => {
		if (naik++) return;
		try {
			while (naik > 0) {
				await satuNaik();
				if (naik) naik--;
			}
		} finally {
			naik = 0;
		}
	};
	const muat = () =>
		new Promise((ok) =>
			frappe.call({
				// the SPBE sites the user reads, with `nonaktif` (a permlevel-1 flag get_list can't send)
				method: "bpt.spbe_laporan.situs",
				type: "GET",
				freeze: false,
				silent: true,
				// the request's own promise, not callback/error: Frappe calls neither on a 401, 403 or a handled exception,
				// which left the page blank until a refresh
			}).then(
				(r) => ok(r?.message || []),
				() => ok(null),
			),
		);
	const pilih = (ro) => {
		if (!daftar.length) return pesan("Belum ada SPBE yang bisa Anda lihat.");
		if (ro.plant_floor && daftar.some((x) => x.name === ro.plant_floor)) return keTwin(ro.plant_floor);
		if (twin) return keTwin(aktif);
		if (daftar.length === 1) return keTwin(daftar[0].name);
		keMap();
	};
	return {
		tampil(ro) {
			// Frappe leaves frappe.route_options null on a direct load and after a sidebar click (router.js, sidebar.js): a
			// default parameter doesn't cover null, so ro.plant_floor threw after the list came in (Abel 2026-12-01: blank page,
			// then "belum bisa dimuat", until a refresh)
			ro = ro || {};
			if (!siap) {
				// the first view, like BPT Live's: under the mark until the list is in and the map has drawn (15 s cap,
				// so a stalled download never leaves the mark up); a second call meanwhile waits for this one
				awan.classList.add("tutup");
				siap = muat()
					.then((d) => {
						if (d === null) return (siap = null), pesan("SPBE Live belum bisa dimuat."); // the next show tries again
						daftar = d;
						pilih(ro);
						if (peta && !twin) return Promise.race([peta.siap, wait(15000)]);
					})
					.catch((e) => {
						console.error("SPBE Live:", e); // a bug, not the server: the console keeps what it was
						siap = null;
						pesan("SPBE Live belum bisa dimuat.");
					})
					.finally(buka);
				return siap;
			}
			return siap.then(() => daftar && pilih(ro));
		},
		layar: () => (twin && aktif) || "", // the SPBE on the screen, for the Asisten's "SPBE ini"; "" on the map
		jeda: () => {
			twin?.pause();
			peta?.pause();
			feed?.jeda();
		},
	};
};
