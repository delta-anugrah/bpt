// "Halo Perta" wake phrase engine (bpt/public/js/asisten/halo.js) on synthetic speech: macOS `say` (the Indonesian voice
// Damayanti) records the phrase five times at different rates as the user's enrollment, then streams other takes of the
// phrase (alone, inside a sentence, over noise) and other sentences through the detector. It must fire on every
// phrase and on none of the others. macOS only (`say`); no browser, no server. Run: node tools/halotest.mjs
import { execFileSync } from "child_process";
import { mkdtempSync, readFileSync } from "fs";
import { tmpdir } from "os";
import { join } from "path";
import { Fitur, Detektor, Pemicu, Perekam, kalibrasi } from "../bpt/public/js/asisten/halo.js";

const dir = mkdtempSync(join(tmpdir(), "halo-"));
let n = 0;
// a sentence as 16 kHz Int16 samples, 0.4 s of quiet before and after
function ucap(teks, rate = 180, suara = "Damayanti") {
	const f = join(dir, `${n++}.wav`);
	execFileSync("say", ["-v", suara, "-r", String(rate), "--data-format=LEI16@16000", "-o", f, teks]);
	const b = readFileSync(f);
	let p = 12;
	while (b.toString("ascii", p, p + 4) !== "data") p += 8 + b.readUInt32LE(p + 4);
	const pcm = new Int16Array(b.buffer.slice(b.byteOffset + p + 8, b.byteOffset + p + 8 + b.readUInt32LE(p + 4)));
	const out = new Int16Array(pcm.length + 12800);
	out.set(pcm, 6400);
	return out;
}
// a room: low white noise under everything, `snr` dB below the speech's level
let seed = 7;
const acak = () => ((seed = (seed * 1103515245 + 12345) % 2 ** 31) / 2 ** 31) * 2 - 1;
function bising(pcm, snr) {
	let p = 0;
	for (const x of pcm) p += x * x;
	const amp = Math.sqrt(p / pcm.length) * 10 ** (-snr / 20) * Math.sqrt(3);
	return pcm.map((x) => Math.max(-32768, Math.min(32767, x + acak() * amp)));
}
// streamed in the microphone's 40 ms chunks
function frames(pcm) {
	const f = new Fitur(), out = [];
	for (let i = 0; i < pcm.length; i += 640) out.push(...f.tambah(pcm.subarray(i, i + 640)));
	return out;
}
// enrollment as the panel does it: the recorder decides when each take ends
function rekam(pcm) {
	const f = new Fitur(), r = new Perekam();
	for (let i = 0; i < pcm.length; i += 640) if (r.tambah(f.tambah(pcm.subarray(i, i + 640)))) break;
	return r.frames;
}

const daftar = [165, 180, 195, 210, 175].map((r) => rekam(bising(ucap("Halo Perta", r), 35)));
const k = kalibrasi(daftar);
if (!k) throw new Error("kalibrasi gagal: a take was not cut to the phrase");
console.log("ambang", k.ambang.toFixed(2), "skor daftar", k.skor.map((s) => s.toFixed(2)).join(" "));

// [the best score, how many times the wake decision (Pemicu: the match plus a pause) fired]
const skor = (pcm) => {
	const d = new Detektor(k.templates), p = new Pemicu(k.templates, k.ambang), fs = frames(pcm);
	let m = Infinity, n = 0;
	for (const f of fs) (m = Math.min(m, d.langkah(f.c))), (n += p.tambah(f));
	return [m, n];
};
const POSITIF = [
	["Halo Perta", 170, 40],
	["Halo Perta", 200, 30],
	["Halo Perta", 220, 25],
	["Halo Perta, berapa retest hari ini?", 185, 35],
	["Halo Perta", 190, 25],
	["Halo Perta. Tunjukkan BPT Sumedang", 180, 35],
];
const NEGATIF = [
	["Halo semuanya", 180, 35],
	["Halo pak, apa kabar", 180, 35],
	["Pertamina", 180, 35],
	["Berapa retest hari ini?", 180, 35],
	["Hari ini panas sekali", 180, 35],
	["Tolong buka laporan pertama", 180, 35],
	["Selamat pagi semua, mari kita mulai rapat", 180, 35],
	["Perta pas", 180, 35],
	["Halo Pertiwi", 180, 35],
	["Halo Pertamina", 180, 35],
	["Halo Pertamina, berapa retest hari ini", 200, 30],
	["Kita kerja sama dengan Pertamina hari ini", 180, 35],
];
const gagal = [];
for (const [t, r, snr] of POSITIF) {
	const [s, n] = skor(bising(ucap(t, r), snr));
	console.log(n === 1 ? "ok  " : "GAGAL", "positif", s.toFixed(2), `x${n}`, `"${t}" r${r} snr${snr}`);
	if (n !== 1) gagal.push(t);
}
for (const [t, r, snr] of NEGATIF) {
	const [s, n] = skor(bising(ucap(t, r), snr));
	console.log(n === 0 ? "ok  " : "GAGAL", "negatif", s.toFixed(2), `x${n}`, `"${t}"`);
	if (n !== 0) gagal.push(t);
}
// another speaker (an English voice): told, not judged; the phrase is the user's own voice
console.log("info    lain", skor(bising(ucap("Halo Perta", 180, "Karen"), 35)).map((x) => x.toFixed?.(2) ?? x).join(" x"), '"Halo Perta" oleh suara lain (Karen)');
if (gagal.length) {
	console.log(`GAGAL: ${gagal.length}`);
	process.exit(1);
}
console.log("halotest: lulus");
