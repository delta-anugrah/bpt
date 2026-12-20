// Loaded on demand by the SPBE Live page (frappe.require("spbe_live.bundle.js")); three.js is bundled from this app's node_modules.
// The SPBEs are the SPBE Plant Floors the user may read (Frappe's own permissions and User Permissions scope the list:
// Pertamina every SPBE, a MOR user its MOR's, an SPBE's owner and operator their own). Only the name, code, city and map
// position reach the page; everything moving in the twin is a simulation of PERTA PAS's proposal (twin_spbe.js).
// Like BPT Live it opens on the map of Indonesia (BPT Live's peta.js, its figures off), always, even with one SPBE (Abel
// 2026-11-30); a pin dives into that SPBE's twin, Kembali goes back up. Calls are silent: an error is one line on the page,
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
// BPT Live's Kembali card (bpt_live.bundle.js): white over a twin, frosted glass over the map
const CSS = `.kembali{position:absolute;top:12px;left:16px;width:54px;height:54px;display:grid;place-items:center;pointer-events:auto;cursor:pointer;
  border:1px solid rgb(15 23 42/.08);border-radius:14px;background:#fff;color:#0f1b33;box-shadow:0 4px 16px rgb(15 23 42/.12);transition:background .15s}
.kembali:hover{background:#eef3fc;color:#0455b5}
.kembali.gelap{background:rgb(255 255 255/.45);-webkit-backdrop-filter:blur(18px) saturate(1.6);backdrop-filter:blur(18px) saturate(1.6);
  border-color:transparent;box-shadow:0 10px 30px rgb(2 10 13/.32)}
.kembali svg{width:22px;height:22px}
.kembali[hidden]{display:none}`;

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
	r.innerHTML = `<style>${AWAN_CSS}${CSS}</style>${AWAN_HTML}`;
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

	let twin = null, peta = null, daftar = null, aktif = null, sibuk = false, siap = null;
	const pesan = (teks) => {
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
		if (twin && s.name === aktif) return twin.resume();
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
		kembali.classList.remove("gelap");
		kembali.hidden = false;
	}
	function keMap() {
		const dari = aktif;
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
		if (twin) return lewatAwan(keMap);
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
		jeda: () => {
			twin?.pause();
			peta?.pause();
		},
	};
};
