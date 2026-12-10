// The voice orb (Abel 2026-12-10): a canvas in PERTA PAS blue, replacing orb-ui's "cloud" theme (React, 187 kB vendored).
// Same interface the panel used: mountOrb(el, {size}) -> {set({state, inputVolume, outputVolume}), destroy()}.
//   idle      shrinks to nothing (the orb is mounted before the first tap and shows nothing)
//   listening breathes; its edge ripples with the user's voice (inputVolume 0..1)
//   thinking  the light inside turns faster while a tool runs
//   speaking  swells and ripples with the assistant's voice (outputVolume 0..1)
// It draws only while something moves: an idle orb that has shrunk stops its frame loop. Reduced motion: no ripple or
// breathing, only the size. The state is mirrored on el.dataset.state (the panel's tests read it).
const BIRU = "4,85,181"; // #0455B5, the PERTA PAS mark's blue
const MERAH = "229,38,43"; // #E5262B, the mark's red, a faint warm light inside

export function mountOrb(el, { size = 340 } = {}) {
	const c = document.createElement("canvas");
	const dpr = Math.min(2, window.devicePixelRatio || 1);
	c.width = c.height = Math.round(size * dpr);
	c.style.width = c.style.height = `${size}px`;
	c.style.display = "block";
	el.replaceChildren(c);
	el.dataset.state = "idle";
	const g = c.getContext("2d");
	const tenang = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
	const s = { state: "idle", inputVolume: 0, outputVolume: 0 };
	let skala = 0, masuk = 0, keluar = 0, putar = 0, raf = 0, last = 0;
	const t0 = performance.now();
	const ikut = (a, b, dt, cepat) => a + (b - a) * Math.min(1, dt * cepat);

	function cahaya(x, y, r, warna) {
		const k = g.createRadialGradient(x, y, 0, x, y, r);
		k.addColorStop(0, warna);
		k.addColorStop(1, "rgba(0,0,0,0)");
		g.fillStyle = k;
		g.fillRect(x - r, y - r, 2 * r, 2 * r);
	}

	function gambar(now) {
		raf = 0;
		const dt = Math.min(0.05, (now - last) / 1000);
		last = now;
		const t = (now - t0) / 1000;
		const napas = tenang ? 0 : Math.sin(t * 1.6);
		const target = {
			idle: 0,
			listening: 0.95 + 0.015 * napas + 0.07 * s.inputVolume,
			thinking: 0.93 + (tenang ? 0 : 0.025 * Math.sin(t * 3.2)),
			speaking: 1 + 0.12 * s.outputVolume,
		}[s.state] ?? 0.95;
		skala = ikut(skala, target, dt, 7);
		masuk = ikut(masuk, s.inputVolume, dt, 10);
		keluar = ikut(keluar, s.outputVolume, dt, 10);
		putar += dt * (s.state === "thinking" ? 2.4 : 0.45 + keluar);
		const W = c.width, m = W / 2, R = W * 0.275 * skala;
		g.clearRect(0, 0, W, W);
		if (R > 0.5) {
			const suara = Math.max(masuk, keluar);
			const amp = tenang ? 0 : R * (0.008 + 0.028 * suara + (s.state === "thinking" ? 0.01 : 0));
			g.beginPath();
			for (let i = 0; i <= 120; i++) {
				const a = (i / 120) * Math.PI * 2;
				const r = R + amp * (0.6 * Math.sin(3 * a + t * 2.1) + 0.4 * Math.sin(5 * a - t * 2.9));
				const x = m + r * Math.cos(a), y = m + r * Math.sin(a);
				i ? g.lineTo(x, y) : g.moveTo(x, y);
			}
			g.closePath();
			// the body with its glow
			g.save();
			g.shadowColor = `rgba(${BIRU},${0.3 + 0.35 * suara})`;
			g.shadowBlur = W * (0.05 + 0.07 * suara);
			const isi = g.createRadialGradient(m - R * 0.35, m - R * 0.4, R * 0.05, m, m, R * 1.05);
			isi.addColorStop(0, "#d6e8ff");
			isi.addColorStop(0.32, "#3f8ae8");
			isi.addColorStop(0.72, `rgb(${BIRU})`);
			isi.addColorStop(1, "#022b63");
			g.fillStyle = isi;
			g.fill();
			g.restore();
			// the light moving inside
			g.save();
			g.clip();
			g.globalCompositeOperation = "screen";
			cahaya(m + R * 0.45 * Math.cos(putar), m + R * 0.42 * Math.sin(putar * 1.3), R * 0.85, `rgba(110,180,255,${0.45 + 0.3 * keluar})`);
			cahaya(m + R * 0.5 * Math.cos(2 - putar * 0.8), m + R * 0.45 * Math.sin(1 + putar * 0.9), R * 0.7, `rgba(190,228,255,${0.3 + 0.35 * masuk})`);
			cahaya(m + R * 0.55 * Math.cos(4 + putar * 0.6), m + R * 0.55 * Math.sin(3 - putar * 0.7), R * 0.5, `rgba(${MERAH},${0.12 + 0.18 * keluar})`);
			g.restore();
		}
		if (s.state !== "idle" || skala > 0.002) raf = requestAnimationFrame(gambar);
		else g.clearRect(0, 0, W, W);
	}

	return {
		set(sinyal) {
			Object.assign(s, sinyal);
			el.dataset.state = s.state;
			if (!raf) {
				last = performance.now();
				raf = requestAnimationFrame(gambar);
			}
		},
		destroy() {
			cancelAnimationFrame(raf);
			raf = 0;
			c.remove();
		},
	};
}
