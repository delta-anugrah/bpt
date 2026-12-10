// "Halo Perta": the Asisten's spoken wake phrase (Abel 2026-12-09), heard in this browser only. Nothing leaves the
// page before the phrase is heard: no audio is sent or stored, only the phrase's features (numbers) in localStorage.
// How: the user records the phrase a few times (templates); the microphone's 16 kHz stream becomes 12 MFCCs every
// 10 ms, and an open-start DTW (the template may begin at any frame) scores each template against what was just said,
// so it also fires when the phrase runs straight into a question. A score under the threshold calibrated from the
// user's own recordings starts the voice conversation.
// shortcut: speaker-dependent template matching (who recorded it, a quiet room: it holds to white noise about 25 dB under
// the voice, not 20; spectral subtraction tried 2026-12-09 made it worse, so the browser's own noiseSuppression is relied
// on); a trained keyword model for everyone needs recordings of many people (Abel 2026-12-09: later, after the demo).
// Pure module (no DOM): tools/halotest.mjs runs it in node on recordings.

export const SR = 16000;
const WIN = 400, HOP = 160, N = 512, MEL = 26, CEP = 12;

const HAMMING = Float64Array.from({ length: WIN }, (_, i) => 0.54 - 0.46 * Math.cos((2 * Math.PI * i) / (WIN - 1)));
const BIT = Uint16Array.from({ length: N }, (_, i) => {
	let r = 0;
	for (let b = 0, x = i; b < 9; b++, x >>= 1) r = (r << 1) | (x & 1);
	return r;
});
const COS = Float64Array.from({ length: N / 2 }, (_, k) => Math.cos((2 * Math.PI * k) / N));
const SIN = Float64Array.from({ length: N / 2 }, (_, k) => Math.sin((2 * Math.PI * k) / N));
const mel = (f) => 2595 * Math.log10(1 + f / 700);
const hz = (m) => 700 * (10 ** (m / 2595) - 1);
// triangular mel filters, 80-7600 Hz, as [first bin, weights]
const FILTER = (() => {
	const pts = Array.from({ length: MEL + 2 }, (_, i) => mel(80) + ((mel(7600) - mel(80)) * i) / (MEL + 1));
	const bin = pts.map((m) => Math.floor(((N + 1) * hz(m)) / SR));
	return Array.from({ length: MEL }, (_, m) => {
		const [a, b, c] = [bin[m], bin[m + 1], bin[m + 2]];
		const w = [];
		for (let k = a; k <= c; k++) w.push(k < b ? (k - a) / Math.max(1, b - a) : (c - k) / Math.max(1, c - b));
		return [a, w];
	});
})();
const DCT = Array.from({ length: CEP }, (_, n) => Float64Array.from({ length: MEL }, (_, m) => Math.cos((Math.PI * (n + 1) * (m + 0.5)) / MEL)));

function frameFitur(x) {
	// x: WIN samples in [-1, 1] -> [12 cepstra, energy dB]
	let e = 0;
	for (let i = 0; i < WIN; i++) e += x[i] * x[i];
	const re = new Float64Array(N), im = new Float64Array(N);
	for (let i = 0; i < WIN; i++) re[BIT[i]] = (x[i] - (i ? 0.97 * x[i - 1] : 0)) * HAMMING[i];
	for (let size = 2; size <= N; size *= 2) {
		const half = size / 2, step = N / size;
		for (let i = 0; i < N; i += size) {
			for (let j = 0; j < half; j++) {
				const a = i + j, b = a + half, c = COS[j * step], s = SIN[j * step];
				const tr = re[b] * c + im[b] * s, ti = im[b] * c - re[b] * s;
				re[b] = re[a] - tr;
				im[b] = im[a] - ti;
				re[a] += tr;
				im[a] += ti;
			}
		}
	}
	const logE = new Float64Array(MEL);
	for (let m = 0; m < MEL; m++) {
		const [a, w] = FILTER[m];
		let s = 0;
		for (let k = 0; k < w.length; k++) s += w[k] * (re[a + k] ** 2 + im[a + k] ** 2);
		logE[m] = Math.log(s + 1e-8);
	}
	const c = new Float32Array(CEP);
	for (let n = 0; n < CEP; n++) {
		let s = 0;
		for (let m = 0; m < MEL; m++) s += logE[m] * DCT[n][m];
		c[n] = s;
	}
	return [c, 10 * Math.log10(e / WIN + 1e-10)];
}

// The microphone's Int16 chunks -> frames {c, e} every 10 ms. No mean subtraction: a running mean had not settled in a
// short take, so takes of one speaker differed (a real WhatsApp voice note, 2026-12-09: without it and with the cosine
// distance below, the speaker's own takes scored 0.11-0.15 against each other and the nearest other sentence 0.27).
export class Fitur {
	constructor() {
		this.sisa = new Float32Array(0);
	}
	tambah(pcm) {
		const x = new Float32Array(this.sisa.length + pcm.length);
		x.set(this.sisa);
		for (let i = 0; i < pcm.length; i++) x[this.sisa.length + i] = pcm[i] / 32768;
		const out = [];
		let p = 0;
		for (; p + WIN <= x.length; p += HOP) {
			const [c, e] = frameFitur(x.subarray(p, p + WIN));
			out.push({ c, e });
		}
		this.sisa = x.slice(p);
		return out;
	}
}

// cosine distance: the spectrum's shape, not its loudness
const jarak = (a, b) => {
	let ab = 0, aa = 0, bb = 0;
	for (let n = 0; n < CEP; n++) {
		ab += a[n] * b[n];
		aa += a[n] * a[n];
		bb += b[n] * b[n];
	}
	return 1 - ab / Math.sqrt(aa * bb + 1e-9);
};

// Open-start DTW of every template against the stream: each input frame moves a template on by 0, 1 or 2 frames, the
// path with the lowest mean cost per input frame wins, and a match must last 0.6-1.8x its template.
export class Detektor {
	constructor(templates) {
		this.t = templates.filter((T) => T.length).map((T) => ({ T, D: new Float64Array(T.length).fill(Infinity), L: new Int32Array(T.length) }));
	}
	// one frame in; the best template's score now (Infinity while nothing matches)
	langkah(c) {
		let best = Infinity;
		for (const s of this.t) {
			const { T, D, L } = s, M = T.length;
			const Dn = new Float64Array(M), Ln = new Int32Array(M);
			for (let j = 0; j < M; j++) {
				const cost = jarak(c, T[j]);
				let bd = Infinity, bl = 0, ba = Infinity;
				const coba = (d, l) => {
					const a = (d + cost) / (l + 1);
					if (a < ba) [ba, bd, bl] = [a, d + cost, l + 1];
				};
				if (j === 0) coba(0, 0);
				else {
					coba(D[j - 1], L[j - 1]);
					if (j > 1) coba(D[j - 2], L[j - 2]);
				}
				coba(D[j], L[j]);
				Dn[j] = bd;
				Ln[j] = bl;
			}
			s.D = Dn;
			s.L = Ln;
			const l = Ln[M - 1];
			if (l >= 0.6 * M && l <= 1.8 * M) best = Math.min(best, Dn[M - 1] / l);
		}
		return best;
	}
}

// A recording's frames cut to the spoken part: louder than the quiet start by 10 dB, plus 50 ms either side.
// null when nothing was said or it was too short or too long for the phrase.
export function potong(frames) {
	if (frames.length < 30) return null;
	const es = frames.map((f) => f.e).sort((a, b) => a - b);
	const lantai = es[Math.floor(es.length * 0.1)], puncak = es[es.length - 1];
	if (puncak - lantai < 15) return null;
	const batas = lantai + Math.max(10, (puncak - lantai) * 0.25);
	const idx = frames.flatMap((f, i) => (f.e > batas ? [i] : []));
	const a = Math.max(0, idx[0] - 5), b = Math.min(frames.length, idx[idx.length - 1] + 6);
	return b - a >= 25 && b - a <= 250 ? frames.slice(a, b).map((f) => f.c) : null;
}

// From the user's recordings (each the whole recording's frames): the templates and the threshold. Each recording
// scored against the others gives how far the user's own phrase lands; the threshold sits a margin above the worst.
export const MARGIN = 1.5, AMBANG_MIN = 0.07, AMBANG_MAKS = 0.25;
export function kalibrasi(rekaman) {
	const T = rekaman.map(potong);
	if (T.some((t) => !t) || T.length < 3) return null;
	const skor = rekaman.map((frames, k) => {
		const d = new Detektor(T.filter((_, i) => i !== k));
		let m = Infinity;
		for (const f of frames) m = Math.min(m, d.langkah(f.c));
		return m;
	});
	// bounded both ways: near-identical takes (a synthetic voice) left no room for a slightly faster "Halo Perta", and a
	// loose take must not let other sentences through (the nearest seen: 0.27 for a real voice, 0.10 for the synthetic one)
	return { templates: T, ambang: Math.min(AMBANG_MAKS, Math.max(AMBANG_MIN, Math.max(...skor) * MARGIN)), skor };
}

// Recording one phrase: wait for speech (10 dB over the first 200 ms), end after 0.5 s of quiet or at 4 s.
// "selesai" with the frames, "sunyi" when nothing was said in 4 s.
export class Perekam {
	constructor() {
		this.frames = [];
		this.bicara = 0;
		this.diam = 0;
	}
	tambah(frames) {
		for (const f of frames) {
			this.frames.push(f);
			const n = this.frames.length;
			if (n <= 20) {
				this.lantai = ((this.lantai || 0) * (n - 1) + f.e) / n; // the room's mean level before speaking
				continue;
			}
			if (f.e > this.lantai + 10) (this.bicara++, (this.diam = 0));
			else if (this.bicara >= 15) this.diam++;
			if (this.bicara >= 15 && this.diam >= 50) return "selesai";
			if (n >= 400) return this.bicara >= 15 ? "selesai" : "sunyi";
		}
		return null;
	}
}

// The wake decision on the stream: a template match must be followed by 200 ms of quiet (15 dB under the last second's
// loudest frame) within 400 ms. Without that pause "Halo Pertamina" woke it: "Perta" is how Pertamina starts.
export class Pemicu {
	constructor(templates, ambang) {
		this.d = new Detektor(templates);
		this.ambang = ambang;
		this.e = [];
		this.calon = -1;
		this.diam = 0;
		this.i = 0;
	}
	// one frame in; true on the frame the phrase is taken as said
	tambah({ c, e }) {
		const i = this.i++;
		this.e.push(e);
		if (this.e.length > 100) this.e.shift();
		const puncak = Math.max(...this.e);
		// the quiet run counts on its own: a match may stretch its last template frame over the pause and keep scoring
		this.diam = e < puncak - 15 ? this.diam + 1 : 0;
		if (this.d.langkah(c) < this.ambang && this.calon < 0) this.calon = i; // timed from the first matching frame
		if (this.calon < 0) return false;
		if (this.diam >= 20) {
			this.calon = -1;
			this.d = new Detektor(this.d.t.map((s) => s.T)); // a fresh start: the same words never fire twice
			return true;
		}
		if (i - this.calon > 40) this.calon = -1;
		return false;
	}
}
