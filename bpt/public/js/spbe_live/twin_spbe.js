// SPBE Live: the 3D twin of an SPBE filling floor, after PERTA PAS's proposal film "SPBE CHUNUR COMPANY" (Samuel,
// 2026-11-29). Hand-written (no standalone, no port), mounted by spbe_live.bundle.js:
// mount(host, {assetBase, nama, kode, kota, seed, situs, onPilih, tata}) -> {pause, resume, dispose, dataAsli,
// kunjungan}; tata "ujb" is SPBE Ujung Berung's own site (STASIUN_UJB). dataAsli(true) stops the made-up trucks and
// kunjungan(list, penuh) drives the real gate visits in and out (bpt.spbe_live.kunjungan's rows).
// It renders into a shadow root (no global CSS, no global listeners) and is sized by its host element.
//
// The floor: empty cylinders come off the unload truck onto two extension lines, each with a PERTA PAS scale (Timbang
// Kosong, under 4,95 kg back to the truck), join the existing chain loop, are filled at 12 filling scales by operators,
// dipped through a water basin (leak test), sealed by the seal crew (who tap the caps down), leave the loop on two load
// extension lines with a PERTA PAS scale each (Timbang Isi: under 7,98 kg an operator carries it back to filling) and
// are loaded onto the truck. The scales only weigh: no cylinder is identified (Samuel: "timbangan doang, gaada id"), so
// the panel shows each scale's last reading and averages, never a before/after pair per cylinder.
// Trucks come and go only through the SPBE Gate west of the storage tank (Abel 2026-12-07, spbe-gate's "fokus gate" flow:
// RFID + plate, the driver's Face ID, the APD checklist, then the barrier opens; out: RFID + plate, the barrier opens), and
// the tank stands on loadcells, so its content reads in kg (a PERTA PAS proposal).
// Everything moving and every number is a simulation (SIMULASI badge); only the SPBE's name comes from its Plant Floor.
import * as THREE from 'three';
import {OrbitControls} from 'three/examples/jsm/controls/OrbitControls.js';

const CSS = `:host{--blue:#0455b5;--ink:#0f1b33;--muted:#6b7a99;--line:#e4e9f3;--card:#fff;--bg:#eef2fa;--ok:#137a3a;--ng:#c62828;
  --shadow:0 6px 24px rgba(20,40,90,.10),0 1px 3px rgba(20,40,90,.08)}
*{box-sizing:border-box}
:host{display:block;position:relative;overflow:hidden;background:var(--bg);font:13px/1.35 var(--font-stack, Inter, system-ui, sans-serif);color:var(--ink)}
canvas{position:absolute;inset:0;width:100%;height:100%;display:block;touch-action:none}
.card{background:var(--card);border-radius:14px;box-shadow:var(--shadow)}
/* the cards over the 3D a little see-through, so the floor shows behind them (Abel 2026-11-30) */
.kpi,.panel,.daftar,.info{background:rgba(255,255,255,.8);backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px)}
.lipat-h{display:flex;align-items:center;justify-content:space-between;cursor:pointer;user-select:none}
.lipat-h::after{content:"";width:8px;height:8px;border-right:2px solid var(--muted);border-bottom:2px solid var(--muted);transform:rotate(45deg) translate(-2px,-2px);transition:transform .2s}
.lipat .lipat-h::after{transform:rotate(-135deg)}
.lipat .lipat-h{margin-bottom:0}
.lipat > :not(.lipat-h){display:none !important}
.top{position:absolute;top:12px;left:16px;right:16px;height:54px;display:flex;align-items:center;gap:14px;padding:0 14px;z-index:5}
.top img{height:28px}
.top h1{font-size:16px;margin:0;font-weight:700;white-space:nowrap}
.sp{flex:1}
.site{display:flex;align-items:center;gap:10px;border:1px solid var(--line);border-radius:10px;padding:5px 10px;min-width:0}
.site b{display:block;font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:320px}
.site small{color:var(--muted);font-size:11px}
.tag{background:var(--blue);color:#fff;border-radius:6px;font-size:10px;font-weight:700;padding:3px 6px}
select{font:inherit;border:1px solid var(--line);border-radius:8px;padding:4px 8px;background:#fff;color:var(--ink);max-width:220px}
.sim{background:#fff4d1;color:#8a6400;border-radius:999px;font-size:11px;font-weight:700;padding:4px 10px;letter-spacing:.04em;cursor:help}
.kpis{position:absolute;top:78px;left:16px;display:flex;gap:10px;z-index:4;flex-wrap:wrap;max-width:calc(100% - 380px)}
.kpi{padding:10px 16px;min-width:150px}
.kpi small{color:var(--muted);font-size:12px;display:block}
.kpi b{font-size:30px;line-height:1.15;font-variant-numeric:tabular-nums}
.kpi.ng b{color:var(--ng)}
.kanan{position:absolute;top:78px;right:16px;width:340px;z-index:4;display:flex;flex-direction:column;gap:10px;max-height:calc(100% - 140px);overflow:auto}
.panel{padding:14px 16px}
.gerbang .blok{border-top:1px solid var(--line);padding:8px 0}
.gerbang .kepala{display:flex;align-items:center;justify-content:space-between;font-weight:700}
.gerbang .st{font-size:11px;font-weight:700;border-radius:999px;padding:2px 8px;background:#e8eefb;color:var(--blue)}
.gerbang .st.ok{background:#e3f4e8;color:var(--ok)}.gerbang .st.hold{background:#fff1dc;color:#a35a00}.gerbang .st.diam{background:#eef0f4;color:var(--muted)}
.gerbang .sub{color:var(--muted);font-size:12px;margin:2px 0 4px}
.gerbang .lg{display:flex;gap:6px;font-size:12px;padding:1px 0;color:var(--muted)}
.gerbang .lg.ok{color:var(--ok)}.gerbang .lg.on{color:var(--blue);font-weight:600}.gerbang .lg i{width:12px;font-style:normal;font-weight:800}
.gerbang .peringatan{background:#fff1dc;color:#7a4300;border-radius:8px;padding:6px 8px;font-size:12px;margin-top:4px}
.gerbang table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
.gerbang td{padding:3px 0;font-size:12px;border-top:1px solid var(--line)}.panel.gerbang td:last-child{text-align:right;font-size:12px;font-weight:500}
.panel h3,.daftar h3{margin:0 0 8px;font-size:14px}
.panel table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
.panel td{padding:6px 0;border-top:1px solid var(--line);font-size:14px}
.panel td:last-child{text-align:right;font-size:17px;font-weight:700}
.panel .muted{color:var(--muted);font-size:12px;margin-top:8px}
.daftar{position:absolute;top:178px;left:16px;width:290px;padding:12px 14px;z-index:4;max-height:calc(100% - 200px);overflow:auto}
.daftar button{display:flex;align-items:center;gap:8px;width:100%;border:0;background:none;padding:7px 6px;border-radius:8px;
  font:inherit;color:inherit;text-align:left;cursor:pointer;border-top:1px solid var(--line)}
.daftar button:first-of-type{border-top:0}
.daftar button:hover,.daftar button.aktif{background:#eef3fc}
.daftar .tx{flex:1;min-width:0}.daftar .tx b{display:block;font-size:13px}.daftar .tx small{color:var(--muted);font-size:11px}
.daftar .nl{font-size:12px;font-weight:700;font-variant-numeric:tabular-nums;white-space:nowrap}
.daftar i{width:18px;height:18px;border-radius:50%;background:#ffd23f;flex:none;display:grid;place-items:center;font-style:normal;
  font-size:10px;font-weight:800;color:#0f1b33}.daftar i.auto{background:#7ef09b}.daftar i.gate{background:var(--blue);color:#fff;font-size:9px}
.dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;background:#c7cfdd}
.dot.ok{background:#22c55e}.dot.ng{background:#e5262b}
/* station pins as on the BPT twins (Abel 2026-12-01): a numbered dot, green auto, yellow manual; the name on hover */
.lbl{position:absolute;left:0;top:0;z-index:3;display:flex;flex-direction:column;align-items:center;pointer-events:none;cursor:pointer}
.lbl:hover,.lbl.on{z-index:5}
.lbl .b{display:flex;align-items:center;gap:6px;background:#fff;border-radius:999px;padding:3px;box-shadow:var(--shadow);font-size:11px;
  font-weight:600;white-space:nowrap;pointer-events:auto}
.lbl .n{width:20px;height:20px;border-radius:50%;display:grid;place-items:center;font-size:10px;font-weight:800;color:#0f1b33;background:#ffd23f}
.lbl.auto .n{background:#7ef09b}
.lbl.gate .n{background:var(--blue);color:#fff;font-size:9px}
.lbl .t{display:none;padding-right:8px}
.lbl:hover .t,.lbl.on .t{display:inline}
.lbl.on .b{outline:2px solid var(--blue)}
.lbl small{color:var(--muted);font-weight:500;font-size:10px;margin-left:5px}
.lbl::after{content:"";width:2px;height:10px;background:rgba(15,27,51,.35)}
.info{position:absolute;left:322px;bottom:16px;width:340px;padding:14px 16px;z-index:4;display:none}
.info.buka{display:block}
.info h3{margin:0 0 2px;font-size:14px}.info .mode{font-size:10px;font-weight:700;letter-spacing:.08em;color:var(--muted)}
.info p{margin:8px 0 0;color:#33405e}
.info button{position:absolute;top:8px;right:10px;border:0;background:none;font-size:18px;color:var(--muted);cursor:pointer}
.hint{position:absolute;left:50%;transform:translateX(-50%);bottom:14px;white-space:nowrap;color:#33405e;font-size:12px;font-weight:500;z-index:3;
  background:rgba(255,255,255,.85);border-radius:999px;padding:5px 14px;box-shadow:var(--shadow)}
.kosong{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:14px}
@media (max-height:640px){.daftar{display:none}}
@media (max-width:760px){.kanan,.hint,.daftar{display:none}.kpis{max-width:calc(100% - 32px)}.kpi{min-width:0;padding:8px 10px}.kpi b{font-size:17px}
  .top h1,.top img{display:none}.info{left:16px;right:16px;width:auto;bottom:132px;z-index:6;background:#fff}
  /* the picker already names the site; both do not fit */
  .top:has(select) :is(.site,.sp){display:none}.top select{flex:1;min-width:0;max-width:none}}`;

// thresholds from the proposal's narration
const MIN_KOSONG = 4.95, MIN_ISI = 7.98;
// the chain runs at 0,5 m/s so the fill operators can take a cylinder off it and put one back by hand (Abel 2026-11-30)
const BELT_Y = 0.75, GAP = 0.42, V_LOOP = 0.5, V_LINE = 0.6;
const kg = (v) => v.toFixed(2).replace('.', ',') + ' kg';
const angka = (n) => Math.round(n).toLocaleString('id-ID');

function rng(seed) {  // mulberry32
  let a = seed >>> 0 || 1;
  return () => { a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}

// a path of line and arc segments on the floor plane (x, z); at(s) -> {x, z, a}
class Jalur {
  constructor(segs, tutup = false) {
    this.segs = segs.map((g) => ({...g, len: g.c ? Math.abs(g.a1 - g.a0) * g.r : Math.hypot(g.b[0] - g.a[0], g.b[1] - g.a[1])}));
    this.len = this.segs.reduce((n, g) => n + g.len, 0);
    this.tutup = tutup;
    this.isi = [];
  }
  at(s) {
    if (this.tutup) s = ((s % this.len) + this.len) % this.len;
    for (const g of this.segs) {
      if (s <= g.len || g === this.segs[this.segs.length - 1]) {
        const f = g.len ? Math.min(1, s / g.len) : 0;
        if (g.c) { const t = g.a0 + (g.a1 - g.a0) * f; return {x: g.c[0] + g.r * Math.cos(t), z: g.c[1] + g.r * Math.sin(t)}; }
        return {x: g.a[0] + (g.b[0] - g.a[0]) * f, z: g.a[1] + (g.b[1] - g.a[1]) * f};
      }
      s -= g.len;
    }
  }
  dekat(x, z) {  // the s nearest to (x, z), by sampling
    let best = 0, d = Infinity;
    for (let s = 0; s <= this.len; s += 0.02) { const p = this.at(s), e = (p.x - x) ** 2 + (p.z - z) ** 2; if (e < d) { d = e; best = s; } }
    return best;
  }
}
const garis = (a, b) => ({a, b});

// the loop: x -12..12, z -5..5, corners r 2; s = 0 at (10, -5) heading west (north side), then west side south,
// south side east (the fillers), east side north (leak basin, seal crew), back
const LOOP = new Jalur([
  garis([10, -5], [-10, -5]), {c: [-10, -3], r: 2, a0: -Math.PI / 2, a1: -Math.PI},
  garis([-12, -3], [-12, 3]), {c: [-10, 3], r: 2, a0: Math.PI, a1: Math.PI / 2},
  garis([-10, 5], [10, 5]), {c: [10, 3], r: 2, a0: Math.PI / 2, a1: 0},
  garis([12, 3], [12, -3]), {c: [10, -3], r: 2, a0: 0, a1: -Math.PI / 2},
], true);
const Z_SKALA = -8.6, Z_TRUK = -12.2;
// the SPBE Gate (Abel 2026-12-08: one gate for in and out, as a real SPBE has): a fence line at x -29, close west of the
// storage tank, across one 8 m lane (z -35 to -27; trucks up to 6 m, so no island) used in turns: in heading east, out
// heading west, along its middle. Two 4 m barrier arms from both sides open together; the gate keeper's post stands
// south of the lane on the barrier line. Trucks drive on the left with the driver on the right: south coming in.
const GERBANG = {x: -29, z0: -35, z1: -27, jalur: -31};
const MUKA = 5.2;  // a truck's centre to its front bumper
// where a truck's centre stops: its front at the stop line, 2,5 m before the barrier in its direction
const HENTI_MASUK = GERBANG.x - 2.5 - MUKA, HENTI_KELUAR = GERBANG.x + 2.5 + MUKA;
const POS_X = GERBANG.x, POS_Z = GERBANG.z1 + 2.2;  // the post, south of the lane, on the barrier line
const PINTU_X = HENTI_MASUK + 4.2;  // the cab's door of a truck stopped at the in stop line
const X_LUAR = -96;  // where a truck appears and disappears, fading over 25 m
const Z_PARKIR = -16.2;
const MASUK = [-7, -5].map((x) => ({x, jalur: new Jalur([garis([x, Z_TRUK], [x, -5.42])]), tolak: new Jalur([garis([x, Z_SKALA], [x + (x < -6 ? -1.7 : 1.7), Z_SKALA])])}));
const KELUAR = [7, 5].map((x) => ({x, jalur: new Jalur([garis([x, -5.42], [x, Z_TRUK])]), tolak: new Jalur([garis([x, Z_SKALA], [x + (x > 6 ? 1.7 : -1.7), Z_SKALA])])}));
for (const m of MASUK) { m.sLoop = LOOP.dekat(m.x, -5); m.sSkala = Math.abs(Z_SKALA - Z_TRUK); }
for (const k of KELUAR) { k.sLoop = LOOP.dekat(k.x, -5); k.sSkala = Math.abs(Z_SKALA + 5.42); }
const KELOMPOK_ISI = [[0, 1], [2, 3], [4, 5], [6, 7], [8, 9], [10, 11]];  // each fill operator's two fillers (6, Abel 2026-11-30)
const PENGISI = Array.from({length: 12}, (_, i) => ({i, x: -8.25 + 1.5 * i, z: 7.15}));
for (const f of PENGISI) f.sLoop = LOOP.dekat(f.x, 5);
// an empty that reached the last filler without being taken stops there, so none goes on to the leak test and the seal crew
const S_TAHAN = LOOP.dekat(PENGISI[11].x + 0.35, 5);
const S_SELATAN = LOOP.dekat(-10, 5);  // s at the start of the south side; there s = S_SELATAN + x + 10
const BAK = {z0: 2.7, z1: 0.5};  // the leak test basin on the east side
const S_BAK = [LOOP.dekat(12, BAK.z0), LOOP.dekat(12, BAK.z1)];
// the seal: put on (sits high) between the two fitters, tapped down (sits lower, darker) at the hammer (Abel 2026-11-30)
const S_PASANG = LOOP.dekat(12, -1.9), S_KETOK = LOOP.dekat(12, -3.1);
const celup = (s) => {  // how far a cylinder dips below the belt in the basin
  const [a, b] = S_BAK, m = 0.35;
  if (s <= a || s >= b) return 0;
  const f = Math.min(1, (s - a) / m, (b - s) / m);
  return 0.5 * (0.5 - 0.5 * Math.cos(Math.PI * f));  // deep enough that the cylinder's top goes under the water
};

const STASIUN_STD = [
  {k: 'gerbang', no: 'G1', gate: true, n: 'Gate SPBE', sub: 'IN / OUT · RFID + kamera plat', p: [GERBANG.x, 4.6, GERBANG.jalur], cam: [12, 9, -14],
    d: 'Satu lajur 8 m dipakai bergantian: truk masuk dari barat, truk keluar dari timur, tidak pernah berpapasan. Tiang RFID (ungu) di sisi sopir membaca stiker RFID saat truk mendekat; truk berhenti di garis stop 2,5 m sebelum palang dan kamera plat (biru) membaca plat nomor. Tiap alat punya lampu kecil: abu siaga, kuning membaca, hijau terbaca. Lampu gate: merah kosong atau HOLD, kuning memeriksa, hijau baru setelah semua alat hijau; dua palang 4 m lalu buka bersama. Gagal: HOLD, gate keeper memilih Izinkan (wajib alasan) atau Tolak. Keluar tanpa Face ID.'},
  {k: 'pos', no: 'G2', gate: true, n: 'Pos Gate Keeper', sub: 'Face ID tablet · APD', p: [POS_X, 4, POS_Z], cam: [9, 6, -12],
    d: 'Pos di sisi selatan, sejajar garis palang. AMT truk masuk turun, berjalan ke tablet Face ID di dinding barat pos tanpa melewati alat lain (dicocokkan hanya ke kru kendaraan itu), gate keeper mencentang APD di tablet yang sama, lalu AMT kembali ke truk.'},
  {k: 'bongkar', n: 'Bongkar', mode: 'OPERATOR', p: [-6, 1, -13.5], cam: [4, 7, -9],
    d: 'Tabung kosong dibongkar dari truk ke konveyor ekstensi oleh dua operator. Truk yang sudah kosong pergi, truk berikutnya datang dan mundur ke dok.'},
  {k: 'kosong', n: 'Timbang Kosong', sub: '2 timbangan PERTA PAS', auto: true, p: [-6, 1.6, Z_SKALA], cam: [3, 6, 2],
    d: 'Usulan: dua timbangan PERTA PAS di konveyor ekstensi bongkar menimbang setiap tabung kosong. Di bawah 4,95 kg dipisahkan dan dikembalikan ke truk; yang lolos masuk ke konveyor utama.'},
  {k: 'isi', n: 'Pengisian', sub: '12 timbangan isi', man: true, p: [0, 0.3, 3.8], lihat: [0, 1, 6.2], cam: [0, 6, -12],  // the whole row, operators' heads included (Abel 2026-11-30)
    d: 'Delapan operator, masing-masing satu atau dua timbangan isi: mengambil tabung kosong dari konveyor ke timbangan, mengisi 3 kg gas, lalu menaruh tabung penuh kembali ke konveyor.'},
  {k: 'bocor', n: 'Leak Test', sub: 'baskom air', man: true, p: [12, 1.2, 1.6], cam: [-6, 4.5, 3],
    d: 'Tabung dicelupkan ke baskom air di konveyor; gelembung berarti bocor.'},
  {k: 'segel', n: 'Pemasangan Segel', sub: '3 operator', man: true, p: [12, 1.6, -2.2], cam: [-6, 3.5, -1],
    d: 'Setelah diisi, dua operator memasang segel dan satu operator mengetoknya supaya rapat.'},
  {k: 'penuh', n: 'Timbang Isi', sub: '2 timbangan PERTA PAS', auto: true, p: [6, 1.6, Z_SKALA], cam: [-3, 6, 2],
    d: 'Usulan: sebelum dimuat, dua timbangan PERTA PAS di ekstensi muat menimbang ulang setiap tabung. 7,98 kg ke atas lanjut ke truk; yang kurang dikembalikan operator ke pengisian.'},
  {k: 'muat', n: 'Muat ke Truk', mode: 'OPERATOR', p: [6, 1, -13.5], cam: [-4, 7, -9],
    d: 'Tabung terisi dimuat kembali ke truk agen. Truk yang sudah penuh berangkat, truk kosong berikutnya masuk.'},
  {k: 'tangki', no: 'T', auto: true, n: 'Tangki Timbun', sub: '4 loadcell · usulan', p: [-22, 4.4, 5.5], cam: [-12, 9, -22],
    d: 'Usulan: tangki timbun LPG berdiri di atas 4 loadcell, jadi isinya terbaca dalam kg. Berkurang saat tabung diisi, bertambah saat skid tank mengisi tangki.'},
];
// SPBE Ujung Berung's own site (Abel 2026-12-20, from his sketch and the satellite photo; `tata: 'ujb'`): the filling
// floor, the gate and its lane stay, and the site around them follows the real one. The 2-way lane runs from the public
// road (a road across its end, X_JALAN) through PINTU MASUK & KELUAR, past the security post and the tangga pengawas
// (a raised platform to look into a truck's bed), to the gate; the office beside the entrance; the two bullet
// storage tanks across the lane from the building, in their own fenced compound. Built in the standard frame, then
// mirrored east-west in mount (coming in, the building is on the left as in the photo): the world's -x is its north.
const X_JALAN = -51.5, X_PINTU = -46, BELOK = 6;  // the public road's centre; the site's front fence and its entrance
const UJB = {
  tangki: [[-33, -50], [-25, -50]],  // level with the gate (Abel 2026-12-21)
  kompresor: [[-26, -7.5], [-22, -7.5]],
  // the truck park across the lane, where the tanks stood (Abel 2026-12-21): the unload truck's spot, the load truck's
  parkir: {[-6]: -18, [6]: -4}, zParkir: -44,  // two air compressors between the building and the office (Abel 2026-12-21)
  pos: [-41.5, -19.5], tangga: [-33.5, -25.2], kantor: [-35, -15],
};
const STASIUN_UJB = [
  {k: 'pintu', no: 'P', gate: true, n: 'Pintu Masuk & Keluar', sub: 'dari jalan raya · 2 arah', p: [X_PINTU, 4, GERBANG.jalur], cam: [14, 12, -18],
    d: 'Satu-satunya jalan masuk dan keluar dari jalan raya. Lajur 2 arah ini menuju gate; di kirinya pos keamanan, tangga pengawas dan kantor.'},
  {k: 'satpam', no: 'K', gate: true, n: 'Pos Keamanan', sub: 'security', p: [UJB.pos[0], 4, UJB.pos[1]], cam: [10, 8, -12],
    d: 'Pos security di samping pintu masuk, menghadap lajur.'},
  {k: 'tangga', no: 'TP', gate: true, n: 'Tangga Pengawas', sub: 'cek tabung di bak truk', p: [UJB.tangga[0], 4.6, UJB.tangga[1]], cam: [8, 8, -12],
    d: 'Panggung bertangga di samping tiang RFID, dengan CCTV ke arah dalam. Saat truk keluar, palang sudah terbuka dan truk berhenti di tengah gate: gate keeper naik untuk melihat muatan di bak truk (CCTV ikut merekam), turun, memberi dokumen ke AMT, lalu truk keluar.'},
  // no gate keeper's post here (Abel 2026-12-20): the Face ID tablet hangs on the RFID pole
  ...STASIUN_STD.filter((st) => st.k !== 'pos').map((st) => st.k === 'gerbang' ? {...st, p: [GERBANG.x, 4.6, GERBANG.z0 - 1], d: st.d.replace('truk masuk dari barat, truk keluar dari timur', 'truk masuk dari pintu jalan raya, truk keluar ke arah yang sama')}
    : st.k === 'tangki' ? {...st, n: 'Tangki Timbun', sub: '2 tangki', p: [-29, 5, -50], cam: [-24, 18, 26],
      d: 'Dua tangki timbun LPG di kompleksnya sendiri, di seberang lajur dari gedung SPBE. Usulan: tiap tangki berdiri di atas 4 loadcell, jadi isinya terbaca dalam kg. Berkurang saat tabung diisi, bertambah saat skid tank mengisi tangki.'}
    : st),
  {k: 'kantor', no: 'B', n: 'Kantor', sub: 'kantor SPBE', ket: 'Kantor', p: [UJB.kantor[0], 5, UJB.kantor[1]], cam: [16, 12, -16],
    d: 'Kantor SPBE di samping pintu masuk.'},
  {k: 'kompresor', no: 'AC', n: 'Air Compressor', sub: '2 unit', ket: 'Utilitas', p: [-24, 4, -7.5], cam: [-12, 10, -14],
    d: 'Dua air compressor di antara gedung SPBE dan kantor, sumber udara tekan untuk mesin pengisian dan conveyor.'},
];
for (const daftar of [STASIUN_STD, STASIUN_UJB]) { let no = 0; for (const st of daftar) st.no ??= String(++no); }

export function mount(host, opt = {}) {
  const {assetBase = '/assets/bpt/images/', nama = 'SPBE', kode = '', kota = '', seed = 1, situs = [], onPilih, tata = ''} = opt;
  // Ujung Berung's site is the standard one mirrored east-west (scene.scale.x = -1 below): coming in from the road the
  // building and the office are on the left and the tanks on the right, as in the photo, while the gate, the trucks
  // and the floor keep their tested geometry (trucks still drive on the left, the driver beside the post). The scene is
  // built in its own frame; the pins and the camera live in the world, so their x is mirrored here
  const ujb = tata === 'ujb', cermin = (p) => p && [-p[0], p[1], p[2]];
  const STASIUN = ujb ? STASIUN_UJB.map((st) => ({...st, p: cermin(st.p), cam: cermin(st.cam), lihat: cermin(st.lihat)})) : STASIUN_STD;
  const root = host.shadowRoot || host.attachShadow({mode: 'open'});
  root.innerHTML = `<style>${CSS}</style><canvas></canvas>
  <div class="top card"><img alt=""><h1>SPBE Live</h1><div class="sp"></div>
    <span class="sim" title="Usulan PERTA PAS. Tabung dan angka di layar ini simulasi, belum dari timbangan.">SIMULASI</span>
    <div class="site"><div><b class="nm"></b><small class="kt"></small></div><span class="tag kd"></span></div></div>
  <div class="kpis"></div>
  <div class="daftar card"><h3 class="lipat-h" title="Lipat / buka">Stasiun</h3></div>
  <div class="kanan">
  <div class="panel card gerbang" data-k="gerbang"><h3 class="lipat-h" title="Lipat / buka">Gate SPBE</h3>
    <div class="blok gm"></div><div class="blok gk"></div>
    <div class="blok"><div class="kepala">Riwayat Kendaraan</div><table class="lb"></table></div>
    <div class="muted">Satu gate, satu lajur bergantian. Masuk: RFID + plat, Face ID, APD; keluar: ${ujb ? 'RFID, truk berhenti di gate, cek muatan dari tangga + CCTV, dokumen' : 'RFID + plat'}. Plat dan nama simulasi.</div></div>
  <div class="panel card" data-k="panel"><h3 class="lipat-h" title="Lipat / buka">Timbangan PERTA PAS</h3><table class="tb"></table><div class="muted rr"></div>
    <div class="muted">Timbangan tidak mengenali tabung (tanpa ID): yang tercatat hanya berat sebelum dan sesudah diisi.</div></div>
  </div>
  <div class="info card"><button aria-label="Tutup">×</button><div class="mode"></div><h3></h3><p></p></div>
  <div class="hint">Seret untuk memutar · scroll untuk zoom · klik nomor stasiun</div>`;
  const $ = (q) => root.querySelector(q);
  $('.top img').src = assetBase + 'pas-logo-transparan.png';
  $('.nm').textContent = nama;
  $('.kt').textContent = kota ? `SPBE · ${kota}` : 'SPBE';
  $('.kd').textContent = kode;
  if (!kode) $('.kd').remove();
  // the station list and the scale panel fold to their heading; the choice is the viewer's own (browser storage)
  for (const kartu of root.querySelectorAll('.daftar, .panel')) {
    const kunci = 'bpt.spbe_live.lipat.' + (kartu.dataset.k || kartu.classList[0]);
    try { if (localStorage.getItem(kunci) === '1') kartu.classList.add('lipat'); } catch (_) { /* storage off: open */ }
    kartu.querySelector('.lipat-h').addEventListener('click', () => {
      const l = kartu.classList.toggle('lipat');
      try { localStorage.setItem(kunci, l ? '1' : '0'); } catch (_) { /* storage off */ }
    });
  }
  if (situs.length > 1) {  // several SPBEs: a picker in the header
    const sel = document.createElement('select');
    for (const s of situs) { const o = document.createElement('option'); o.value = s.name; o.textContent = s.label; o.selected = s.label === nama || s.name === nama; sel.append(o); }
    sel.addEventListener('change', () => onPilih?.(sel.value));
    $('.site').after(sel);
  }

  // ---------- three ----------
  const canvas = $('canvas');
  const renderer = new THREE.WebGLRenderer({canvas, antialias: true});
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0xdfe6f2);
  if (ujb) scene.scale.x = -1;  // three.js flips the faces' winding for a mirrored object itself
  scene.fog = ujb ? new THREE.Fog(0xdfe6f2, 120, 240) : new THREE.Fog(0xdfe6f2, 80, 170);
  const camera = new THREE.PerspectiveCamera(38, 1, 0.5, 400);
  // from the front, so the name board reads (Abel 2026-11-30), wide enough for the gate west of the tank (2026-12-07)
  // Ujung Berung: from behind the public road, as the photo is seen (world x mirrored), the whole site in view
  if (ujb) camera.position.set(92, 66, -28); else camera.position.set(-44, 44, -80);
  const controls = new OrbitControls(camera, canvas);
  if (ujb) controls.target.set(10, 0, -24); else controls.target.set(-17, 0, -19);
  controls.enableDamping = true;
  controls.maxPolarAngle = 1.38;
  controls.minDistance = 5;
  controls.maxDistance = ujb ? 150 : 100;
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8a93a6, 1.6));
  const sun = new THREE.DirectionalLight(0xffffff, 2.2);
  sun.position.set(-14, 30, 18);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048); sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.03;  // no shadow acne on the flat floors
  const bayang = ujb ? 75 : 45;  // Ujung Berung's site reaches the public road, 64 m west
  Object.assign(sun.shadow.camera, {left: -bayang, right: bayang, top: bayang, bottom: -bayang, near: 1, far: ujb ? 160 : 110});
  scene.add(sun);

  const mats = {};
  const mat = (hex, o = {}) => (mats[hex + JSON.stringify(o)] ||= new THREE.MeshStandardMaterial({color: hex, roughness: 0.7, ...o}));
  const box = (w, h, d, m, x, y, z, parent = scene) => {
    const b = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m);
    b.position.set(x, y, z); b.castShadow = b.receiveShadow = true; parent.add(b); return b;
  };
  const tekstur = [];
  function kanvas(w, h, gambar) {
    const c = document.createElement('canvas'); c.width = w; c.height = h;
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4; tekstur.push(t);
    if (ujb) { t.repeat.x = -1; t.offset.x = 1; }  // the mirrored scene would show every text backwards (sprites: below)
    const g = c.getContext('2d');
    const ulang = () => { g.clearRect(0, 0, w, h); gambar(g, w, h); t.needsUpdate = true; };
    ulang();
    return {t, ulang};
  }

  // floor, dock edge, building frame
  const bidang = (w, d, m, x, y, z) => { const p = new THREE.Mesh(new THREE.PlaneGeometry(w, d), m); p.rotation.x = -Math.PI / 2; p.position.set(x, y, z); p.receiveShadow = true; scene.add(p); return p; };
  // the site's floor ends where the road ends, from the gate line to x 26 (Abel 2026-12-07). The floor, the yard and the
  // road never overlap and the ground lies 6 cm under them: overlapping planes 5 mm apart flickered from afar
  const zJalan = (GERBANG.z0 + GERBANG.z1) / 2, xUjung = 26, xLantai = (GERBANG.x + xUjung) / 2, lebar = xUjung - GERBANG.x;
  bidang(lebar, 36, mat(0x9aa1ab, {roughness: 0.95}), xLantai, 0, 5);
  bidang(lebar, -13 - GERBANG.z1, mat(0xc4c8ce, {roughness: 1}), xLantai, 0, (-13 + GERBANG.z1) / 2);
  bidang(260, 160, mat(0xd3d7dc, {roughness: 1}), 0, -0.06, -20);
  // the SPBE's road, one 8 m lane used in turns (Abel 2026-12-08): outside the gate and on through the yard; no centre
  // line, the trucks drive along its middle
  const aspalM = mat(0x4a4f57, {roughness: 0.95}), cat = mat(0xf2f2f2, {roughness: 0.6});
  // Ujung Berung's lane starts at the public road's edge, its edge lines after the entrance's flared mouth
  const xAspal = ujb ? X_JALAN + 5 : X_LUAR - 6, xGaris = ujb ? X_PINTU + 7.5 : X_LUAR;
  bidang(xUjung - xAspal, GERBANG.z1 - GERBANG.z0, aspalM, (xUjung + xAspal) / 2, 0, zJalan);
  for (const z of [GERBANG.z0 + 0.3, GERBANG.z1 - 0.3]) box(xUjung - xGaris, 0.02, 0.15, cat, (xUjung + xGaris) / 2, 0.005, z);
  // the stop lines, 2,5 m before the barrier in each direction
  for (const x of [GERBANG.x - 2.5, GERBANG.x + 2.5]) box(0.3, 0.02, GERBANG.z1 - GERBANG.z0 - 0.6, cat, x, 0.006, zJalan);
  for (let i = 0; i < 30; i++) box(1, 0.06, 0.4, mat(i % 2 ? 0x22252b : 0xf2c200), -14.5 + i, 0.03, -12.75);
  const biru = mat(0x1f5fbf, {roughness: 0.5, metalness: 0.2});
  // no column under the name board at the front (it hid the board, Abel 2026-11-30): the beam spans it
  for (const x of [-16, -8, 0, 8, 16]) for (const z of [-12, 10]) if (x || z > 0) box(0.4, 7.5, 0.4, biru, x, 3.75, z);
  for (const z of [-12, 10]) box(32.4, 0.45, 0.4, biru, 0, 7.5, z);
  for (const x of [-16, -8, 0, 8, 16]) box(0.3, 0.4, 22, biru, x, 7.6, -1);
  const dinding = mat(0xb9c0cb, {roughness: 0.9});
  box(32, 3.2, 0.2, dinding, 0, 1.6, 10.3);
  box(0.2, 3.2, 22, dinding, -16.3, 1.6, -1);
  // the east side (left, seen from the road) closed by a corrugated wall
  const gelombang = kanvas(64, 64, (g, w, h) => { const gr = g.createLinearGradient(0, 0, w, 0); for (const [o, c] of [[0, '#9aa2ad'], [0.5, '#d9dde3'], [1, '#9aa2ad']]) gr.addColorStop(o, c); g.fillStyle = gr; g.fillRect(0, 0, w, h); });
  gelombang.t.wrapS = gelombang.t.wrapT = THREE.RepeatWrapping; gelombang.t.repeat.set(70, 1);
  // 1,6 m high, not to the roof: a full wall hid filling, the leak test and the seal crew from that side (Abel 2026-11-30)
  box(0.2, 1.6, 22.4, new THREE.MeshStandardMaterial({map: gelombang.t, roughness: 0.6, metalness: 0.3}), 16.3, 0.8, -1);

  // LPG storage tank behind the west wall
  const tangki = new THREE.Group();
  const putih = mat(0xf3f5f8, {roughness: 0.35});
  const badan = new THREE.Mesh(new THREE.CylinderGeometry(2.2, 2.2, 14, 32), putih); badan.rotation.x = Math.PI / 2;
  tangki.add(badan);
  for (const z of [-7, 7]) { const k = new THREE.Mesh(new THREE.SphereGeometry(2.2, 24, 16), putih); k.position.z = z; tangki.add(k); }
  // the Pertamina logo (its mark and the word PERTAMINA) on the side the camera sees (west), curved with the shell
  // (Abel 2026-12-07); the word alone until the image loads
  const logoTangki = new Image();
  const labelTangki = kanvas(2048, 512, (g, w, h) => {
    g.fillStyle = '#f3f5f8'; g.fillRect(0, 0, w, h);
    if (logoTangki.naturalWidth) {
      const lh = 400, lw = Math.min(w - 120, (lh * logoTangki.naturalWidth) / logoTangki.naturalHeight);
      g.drawImage(logoTangki, (w - lw) / 2, (h - lh) / 2, lw, lh);
    } else {
      g.fillStyle = '#0b4ea2'; g.font = '900 230px Inter, Arial, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('PERTAMINA', w / 2, h / 2 + 10);
    }
  });
  logoTangki.onload = () => labelTangki.ulang(); logoTangki.src = assetBase + 'pertamina-logo.png';
  labelTangki.t.center.set(0.5, 0.5); labelTangki.t.rotation = Math.PI / 2;
  labelTangki.t.offset.x = 0;  // mirrored (UJB) about the centre, which kanvas's offset would push out of the image
  const labelT = new THREE.Mesh(new THREE.CylinderGeometry(2.215, 2.215, 11, 24, 1, true, -Math.PI / 2 - 0.55 - 0.7, 1.4), new THREE.MeshStandardMaterial({map: labelTangki.t, roughness: 0.4}));
  badan.add(labelT);
  tangki.traverse((m) => { m.castShadow = true; });
  // one tank west of the building; Ujung Berung has two, across the lane (UJB)
  const TANGKI = ujb ? UJB.tangki : [[-22, -2]];
  TANGKI.forEach(([tx, tz], i) => {
    const t = i ? tangki.clone() : tangki;
    t.position.set(tx, 2.8, tz); scene.add(t);
    // its saddles stand on 4 loadcells (the two outer saddles, both ends; a PERTA PAS proposal, Abel 2026-12-07)
    for (const z of [-6, 0, 6]) box(0.5, 0.9, 3, mat(0x5b6270), tx, 0.59, tz + z);
    for (const z of [-6, 6]) for (const o of [-1.1, 1.1]) {
      box(0.62, 0.14, 0.62, mat(0x2b2f36, {metalness: 0.6}), tx, 0.07, tz + z + o);
      box(0.08, 0.06, 0.08, mat(0x22c55e, {emissive: 0x22c55e, emissiveIntensity: 0.8}), tx + 0.34, 0.1, tz + z + o);
    }
  });
  // its content in kg over the tank, always facing the camera
  let isiTangki = 18420 + Math.round(rng(seed ^ 0x7a)() * 900), tangkiTeks = '';
  const papanTangki = kanvas(512, 160, (g, w, h) => {
    g.fillStyle = 'rgba(255,255,255,.92)'; g.beginPath(); g.roundRect(4, 4, w - 8, h - 8, 26); g.fill();
    g.textAlign = 'center';
    // Ujung Berung: the name only, no loadcell figure on the tank (Abel 2026-12-20; the KPI keeps it)
    if (ujb) { g.fillStyle = '#0f1b33'; g.font = '800 58px Inter, Arial'; g.textBaseline = 'middle'; g.fillText('TANGKI TIMBUN', w / 2, h / 2 + 2); return; }
    g.fillStyle = '#6b7a99'; g.font = '700 26px Inter, Arial'; g.fillText('TANGKI TIMBUN · LOADCELL', w / 2, 46);
    g.fillStyle = '#0f1b33'; g.font = '800 64px Inter, Arial'; g.fillText(tangkiTeks, w / 2, 122);
  });
  const spTangki = new THREE.Sprite(new THREE.SpriteMaterial({map: papanTangki.t, depthTest: false}));
  const xT = TANGKI.reduce((n, t) => n + t[0], 0) / TANGKI.length, zT = TANGKI.reduce((n, t) => n + t[1], 0) / TANGKI.length;
  spTangki.scale.set(6.4, 2, 1); spTangki.position.set(xT, ujb ? 8.4 : 6.6, zT); spTangki.renderOrder = 2; scene.add(spTangki);
  const tulisTangki = () => { const t = angka(isiTangki) + ' kg'; if (t !== tangkiTeks) { tangkiTeks = t; papanTangki.ulang(); } };
  tulisTangki();

  // ---------- the SPBE Gate ----------
  const pagarM = mat(0x8a93a3, {transparent: true, opacity: 0.35, side: THREE.DoubleSide}), tiang = mat(0x6b7280, {metalness: 0.5});
  const Z_PAGAR = GERBANG.z0 - 1.5;  // the north fence, just off the road
  for (let z = Z_PAGAR; z < 12; z += 2.5) {  // the fence along the gate line, open across the road and at the post
    if (z + 2.5 > GERBANG.z0 - 1 && z < POS_Z + 1.2) continue;
    box(0.1, 2, 0.1, tiang, GERBANG.x, 1, z); box(0.04, 1.8, 2.5, pagarM, GERBANG.x, 1, z + 1.25);
  }
  for (let x = GERBANG.x; x < 26; x += 2.5) {
    if (ujb && x > -24 && x < 10) continue;  // open into the truck park
    box(0.1, 2, 0.1, tiang, x, 1, Z_PAGAR); box(2.5, 1.8, 0.04, pagarM, x + 1.25, 1, Z_PAGAR); }
  const belang = kanvas(128, 16, (g, w, h) => { for (let i = 0; i < 8; i++) { g.fillStyle = i % 2 ? '#ffffff' : '#d62f2a'; g.fillRect((i * w) / 8, 0, w / 8, h); } });
  const hitamM = mat(0x1b1e24, {roughness: 0.5});
  // text painted on the road, upright for the camera (its top to the north)
  const catJalan = (teks, x, z) => {
    const c = kanvas(256, 128, (g, w, h) => { g.fillStyle = '#fff'; g.font = '900 104px Inter, Arial, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(teks, w / 2, h / 2 + 6); });
    const p = new THREE.Mesh(new THREE.PlaneGeometry(3.4, 1.7), new THREE.MeshStandardMaterial({map: c.t, transparent: true, roughness: 0.6}));
    p.rotation.set(-Math.PI / 2, 0, Math.PI); p.position.set(x, 0.012, z); p.receiveShadow = true; scene.add(p);
  };
  // a sign over a reader pole, always facing the camera
  const tanda = (teks, warna, x, y, z) => {
    const c = kanvas(256, 128, (g, w, h) => { g.fillStyle = warna; g.beginPath(); g.roundRect(6, 6, w - 12, h - 12, 22); g.fill(); g.fillStyle = '#fff'; g.font = '900 78px Inter, Arial, sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(teks, w / 2, h / 2 + 4); });
    const s = new THREE.Sprite(new THREE.SpriteMaterial({map: c.t})); s.scale.set(1.6, 0.8, 1); s.position.set(x, y, z); scene.add(s);
  };
  if (!ujb) { catJalan('IN', GERBANG.x - 11, GERBANG.jalur); catJalan('OUT', GERBANG.x + 11, GERBANG.jalur); }
  // each device's small lamp (Abel 2026-12-08): grey idle, yellow reading, green read
  const WARNA_ALAT = {abu: 0x9ca3af, kuning: 0xf5b400, hijau: 0x22c55e};
  function lampuAlat(x, y, z) {
    const m = new THREE.MeshStandardMaterial({color: WARNA_ALAT.abu, emissive: WARNA_ALAT.abu, emissiveIntensity: 0.3, roughness: 0.4});
    const l = new THREE.Mesh(new THREE.SphereGeometry(0.08, 10, 8), m); l.position.set(x, y, z); scene.add(l);
    let k0 = 'abu';
    return {set(k) { if (k === k0) return; k0 = k; m.color.set(WARNA_ALAT[k]); m.emissive.set(WARNA_ALAT[k]); m.emissiveIntensity = k === 'abu' ? 0.3 : 0.9; }};
  }
  // an RFID pole (purple) at the roadside on the driver's side, before the stop line: it reads while the truck comes up
  // (nothing over the lane: a tall load must pass). ke: from the roadside toward the lane
  function tiangRfid(x, z, ke, teks, warna) {
    const ungu = mat(0x7c3aed, {roughness: 0.45});
    box(0.14, 3.2, 0.14, ungu, x, 1.6, z);
    box(0.5, 0.5, 0.12, mat(0xf5f6f8, {roughness: 0.4}), x, 2.9, z + ke * 0.13);  // the reader, facing the lane
    tanda(teks, warna, x, 3.95, z);
    return lampuAlat(x, 3.3, z);
  }
  // a plate camera (blue) on a low post just before the barrier, aimed at the plate of a truck stopped at the stop line
  function kameraPlat(x, z, kx, kz) {
    box(0.1, 1.0, 0.1, tiang, x, 0.5, z);
    const kam = box(0.24, 0.2, 0.42, mat(0x1d4ed8, {roughness: 0.4}), x, 1.1, z); kam.rotation.y = Math.atan2(kx - x, kz - z);
    return lampuAlat(x, 1.32, z);
  }
  const J = GERBANG.jalur, S = GERBANG.x - 2.5, N = GERBANG.x + 2.5;  // the lane's middle; the in and out stop lines
  // Ujung Berung (Abel 2026-12-20): one pole beside the lane before the gate carries both readers, IN facing the
  // trucks coming from the entrance and OUT facing the trucks leaving through the gate, the plate camera (read on the
  // way in only) aimed at the entrance, and the Face ID tablet toward the lane
  const TIANG = [GERBANG.x - 1.2, GERBANG.z1 + 0.6];  // just before the barrier's post (Abel 2026-12-20)
  function tiangUjb([x, z]) {
    const putih = mat(0xf5f6f8, {roughness: 0.4});
    box(0.14, 3.4, 0.14, mat(0x7c3aed, {roughness: 0.45}), x, 1.7, z);
    for (const ke of [-1, 1]) box(0.12, 0.5, 0.5, putih, x + ke * 0.13, 2.9, z);  // the IN reader (west) and the OUT reader (east)
    tanda('IN', '#16a34a', x, 3.95, z); tanda('OUT', '#d62f2a', x, 4.8, z);
    const kam = box(0.24, 0.2, 0.42, mat(0x1d4ed8, {roughness: 0.4}), x - 0.2, 2.2, z); kam.rotation.y = Math.atan2(-12, J - z);
    box(0.04, 0.34, 0.48, hitamM, x, 1.3, z - 0.1).rotation.y = Math.PI / 2;
    box(0.01, 0.26, 0.4, mat(0x5fa8ff, {emissive: 0x2563eb, emissiveIntensity: 0.6, roughness: 0.2}), x, 1.3, z - 0.13).rotation.y = Math.PI / 2;
    return {rfidMasuk: lampuAlat(x - 0.3, 3.3, z), rfidKeluar: lampuAlat(x + 0.3, 3.3, z), kamMasuk: lampuAlat(x - 0.2, 2.42, z),
      kamKeluar: {set() {}}, wajah: lampuAlat(x, 1.58, z - 0.1)};
  }
  const alat = ujb ? tiangUjb(TIANG) : {
    rfidMasuk: tiangRfid(S - 4, GERBANG.z1 + 0.6, -1, 'IN', '#16a34a'),
    kamMasuk: kameraPlat(GERBANG.x - 0.9, GERBANG.z1 + 0.5, S, J),
    rfidKeluar: tiangRfid(N + 4, GERBANG.z0 - 0.6, 1, 'OUT', '#d62f2a'),
    kamKeluar: kameraPlat(GERBANG.x + 0.9, GERBANG.z0 - 0.5, N, J),
  };
  // the barrier (Abel 2026-12-08): a 4 m arm from each side of the lane, both up together, and the gate lamp on both
  // posts: red empty or HOLD, yellow checking, green only once every device of that truck's direction is green
  const lm = new THREE.MeshStandardMaterial({color: 0xe5262b, emissive: 0xe5262b, emissiveIntensity: 0.9, roughness: 0.4});
  const engsel = [[GERBANG.z0 - 0.3, 1], [GERBANG.z1 + 0.3, -1]].map(([zp, a]) => {
    box(0.4, 1.1, 0.4, mat(0xf2c200), GERBANG.x, 0.55, zp);
    const lp = new THREE.Mesh(new THREE.SphereGeometry(0.13, 12, 8), lm); lp.position.set(GERBANG.x, 1.25, zp); scene.add(lp);
    const e = new THREE.Group(); e.position.set(GERBANG.x, 0.95, zp); scene.add(e);
    const t = belang.t.clone(); t.needsUpdate = true; tekstur.push(t);
    const panjang = Math.abs(J - zp) - 0.2;
    const lengan = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.12, panjang), new THREE.MeshStandardMaterial({map: t, roughness: 0.5}));
    lengan.position.z = a * (panjang / 2 + 0.15); lengan.castShadow = true; e.add(lengan);
    return {e, a};
  });
  let w0 = 0xe5262b;
  const palang = {buka: 0,
    set(f) { this.buka = f; for (const {e, a} of engsel) e.rotation.x = -a * f * 1.45; },
    lampu(w) { if (w === w0) return; w0 = w; lm.color.set(w); lm.emissive.set(w); }};
  palang.set(0);
  // the gate keeper's post, south of the lane on the barrier line (Abel 2026-12-07 redrawn, no overlapping faces): a white
  // lower wall, glass inset behind four corner posts, a blue roof with POS GATE on both long faces; the Face ID tablet on
  // its west wall, toward the truck coming in
  const W = 2.4, D = 1.3, Y0 = 0;
  if (!ujb) {
  box(W, 1.0, D, mat(0xf3f5f8, {roughness: 0.5}), POS_X, Y0 + 0.5, POS_Z);
  box(W + 0.06, 0.06, D + 0.06, mat(0xd5dae2), POS_X, Y0 + 1.03, POS_Z);  // the window sill
  for (const ox of [-W / 2 + 0.05, W / 2 - 0.05]) for (const oz of [-D / 2 + 0.05, D / 2 - 0.05]) box(0.1, 1.25, 0.1, mat(0xe6e9ee), POS_X + ox, Y0 + 1.68, POS_Z + oz);
  const kaca = new THREE.Mesh(new THREE.BoxGeometry(W - 0.12, 1.2, D - 0.12), new THREE.MeshStandardMaterial({color: 0x9cc3e8, transparent: true, opacity: 0.3, roughness: 0.1, depthWrite: false}));
  kaca.position.set(POS_X, Y0 + 1.66, POS_Z); kaca.renderOrder = 1; scene.add(kaca);
  const H = 0.38, YA = Y0 + 2.3 + H / 2;
  box(W + 0.3, H, D + 0.2, mat(0x1d55b8, {roughness: 0.6}), POS_X, YA, POS_Z);
  const XT = POS_X - W / 2 - 0.05;  // the tablet on the west wall
  box(0.04, 0.34, 0.48, hitamM, XT, 1.3, POS_Z);
  box(0.01, 0.26, 0.4, mat(0x5fa8ff, {emissive: 0x2563eb, emissiveIntensity: 0.6, roughness: 0.2}), XT - 0.025, 1.3, POS_Z);
  alat.wajah = lampuAlat(XT, 1.58, POS_Z);
  const tulisPos = kanvas(512, 72, (g, w, h) => { g.fillStyle = '#1d55b8'; g.fillRect(0, 0, w, h); g.fillStyle = '#fff'; g.font = '800 44px Inter, Arial'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText('POS GATE', w / 2, h / 2 + 2); });
  for (const s of [-1, 1]) {
    const p = new THREE.Mesh(new THREE.PlaneGeometry(W + 0.2, H - 0.06), new THREE.MeshBasicMaterial({map: tulisPos.t}));
    p.position.set(POS_X, YA, POS_Z + s * ((D + 0.2) / 2 + 0.01)); p.rotation.y = s > 0 ? 0 : Math.PI; scene.add(p);
  }
  }

  // ---------- Ujung Berung's site (UJB above) ----------
  // a sign that always faces the camera, its text shrunk to fit
  const papanTeks = (teks, warna, x, y, z, lebar = 4) => {
    const c = kanvas(512, 128, (g, w, h) => {
      g.fillStyle = warna; g.beginPath(); g.roundRect(6, 6, w - 12, h - 12, 24); g.fill(); g.fillStyle = '#fff'; g.textAlign = 'center'; g.textBaseline = 'middle';
      let fs = 70; do g.font = `800 ${fs}px Inter, Arial, sans-serif`; while (g.measureText(teks).width > w - 50 && --fs > 20);
      g.fillText(teks, w / 2, h / 2 + 3);
    });
    const s = new THREE.Sprite(new THREE.SpriteMaterial({map: c.t})); s.scale.set(lebar, lebar / 4, 1); s.position.set(x, y, z); scene.add(s);
  };
  if (ujb) {
    const halaman = mat(0xc4c8ce, {roughness: 1}), J = GERBANG.jalur, MULUT = X_PINTU + 7;  // the entrance's flared mouth ends at MULUT
    // the public road across the lane's end, a dashed centre line; nothing overlaps (planes side by side, as above)
    bidang(10, 170, aspalM, X_JALAN, 0, -25);
    for (let z = -108; z < 58; z += 6) box(0.15, 0.02, 3, cat, X_JALAN, 0.005, z);
    for (const [z0, z1] of [[GERBANG.z1, J + 8], [J - 8, GERBANG.z0]]) bidang(MULUT - (X_JALAN + 5), z1 - z0, aspalM, (MULUT + X_JALAN + 5) / 2, 0, (z0 + z1) / 2);
    // the yards: outside the gate on the building's side (office, security post, tangga) and across the lane (tanks)
    bidang(GERBANG.x - MULUT, 12 - GERBANG.z1, halaman, (GERBANG.x + MULUT) / 2, 0, (12 + GERBANG.z1) / 2);
    bidang(MULUT - (X_JALAN + 5), 12 - (J + 8), halaman, (MULUT + X_JALAN + 5) / 2, 0, (12 + J + 8) / 2);
    bidang(26 - MULUT, GERBANG.z0 + 62, halaman, (26 + MULUT) / 2, 0, (GERBANG.z0 - 62) / 2);
    bidang(MULUT - (X_JALAN + 5), J - 8 + 62, halaman, (MULUT + X_JALAN + 5) / 2, 0, (J - 8 - 62) / 2);
    // the site's fence: the front along the road, open at PINTU MASUK & KELUAR; the far sides; the tank compound's east end
    const pagar = (x0, z0, x1, z1) => {
      const n = Math.max(1, Math.round(Math.hypot(x1 - x0, z1 - z0) / 2.5)), dx = (x1 - x0) / n, dz = (z1 - z0) / n;
      for (let i = 0; i < n; i++) {
        const x = x0 + dx * i, z = z0 + dz * i;
        box(0.1, 2, 0.1, tiang, x, 1, z); box(Math.abs(dx) || 0.04, 1.8, Math.abs(dz) || 0.04, pagarM, x + dx / 2, 1, z + dz / 2);
      }
    };
    pagar(X_PINTU, -62, X_PINTU, J - 8.5); pagar(X_PINTU, J + 8.5, X_PINTU, 12);
    pagar(X_PINTU, -62, 26, -62); pagar(X_PINTU, 12, GERBANG.x, 12); pagar(26, -62, 26, GERBANG.z0 - 1.5);
    for (const z of [J - 8.5, J + 8.5]) box(0.7, 2.6, 0.7, mat(0xf3f5f8, {roughness: 0.5}), X_PINTU, 1.3, z);  // the entrance's pillars
    papanTeks('PINTU MASUK & KELUAR', '#0455b5', X_PINTU, 3.6, J + 8.5, 6);
    // the security post beside the entrance
    const [px, pz] = UJB.pos;
    box(3.2, 2.6, 3.2, mat(0xf3f5f8, {roughness: 0.5}), px, 1.3, pz);
    box(2.2, 0.9, 0.04, mat(0x9cc3e8, {roughness: 0.1}), px, 1.7, pz - 1.62);  // its window toward the lane
    box(3.6, 0.3, 3.6, mat(0x1d55b8, {roughness: 0.6}), px, 2.75, pz);
    papanTeks('POS KEAMANAN', '#1d55b8', px, 3.6, pz, 4);
    // the tangga pengawas: a 2,6 m platform beside the lane, rails, stairs down away from the lane
    const [tx, tz] = UJB.tangga, kuningM = mat(0xf2c200, {roughness: 0.5}), besi = mat(0x5b6270, {metalness: 0.5});
    box(3.2, 0.12, 1.6, besi, tx, 2.6, tz);
    for (const ox of [-1.5, 1.5]) for (const oz of [-0.7, 0.7]) box(0.1, 2.6, 0.1, besi, tx + ox, 1.3, tz + oz);
    box(3.2, 0.06, 0.06, kuningM, tx, 3.6, tz - 0.78); for (const ox of [-1.5, 1.5]) box(0.06, 1, 1.6, kuningM, tx + ox, 3.1, tz);
    for (let i = 0; i < 9; i++) box(1, 0.08, 0.32, besi, tx + 1, 2.6 - (i + 1) * 0.29, tz + 0.95 + i * 0.3);
    papanTeks('TANGGA PENGAWAS', '#0f1b33', tx, 4.5, tz, 4.2);
    // its CCTV on the rail's east post, looking into the site at the truck stopped in the gate
    box(0.08, 0.5, 0.08, besi, tx + 1.5, 3.85, tz - 0.7);
    box(0.42, 0.2, 0.22, mat(0xf5f6f8, {roughness: 0.4}), tx + 1.62, 4.1, tz - 0.7).rotation.z = -0.2;
    alat.cctv = lampuAlat(tx + 1.62, 4.26, tz - 0.7);
    // the office: a long low office, its windows toward the lane
    const [kx, kz] = UJB.kantor;
    box(9, 3.2, 5, mat(0xe9ecf1, {roughness: 0.8}), kx, 1.6, kz);
    for (let i = 0; i < 3; i++) box(1.6, 1.1, 0.04, mat(0x9cc3e8, {roughness: 0.1}), kx - 2.8 + i * 2.8, 1.8, kz - 2.52);
    box(9.6, 0.35, 5.6, mat(0x9b4a2f, {roughness: 0.7}), kx, 3.4, kz);
    papanTeks('KANTOR', '#0455b5', kx, 4.6, kz - 2.9, 3.2);
    // two air compressors on a concrete pad: a horizontal receiver tank on legs, the motor and pump on top
    const tabungM = mat(0x2f6fb5, {roughness: 0.4, metalness: 0.3}), mesinM = mat(0x3a3f47, {roughness: 0.6, metalness: 0.4});
    for (const [ax, az] of UJB.kompresor) {
      const g = new THREE.Group(); g.position.set(ax, 0, az); g.rotation.y = Math.PI / 2; scene.add(g);  // its tank along the lane (Abel 2026-12-21)
      box(3.2, 0.15, 1.8, mat(0xb8bcc3, {roughness: 1}), 0, 0.075, 0, g);
      const tb = new THREE.Mesh(new THREE.CylinderGeometry(0.55, 0.55, 2.4, 18), tabungM); tb.rotation.z = Math.PI / 2; tb.position.set(0, 0.85, 0); tb.castShadow = true; g.add(tb);
      for (const ox of [-0.8, 0.8]) box(0.12, 0.35, 0.6, mesinM, ox, 0.32, 0, g);
      box(1, 0.5, 0.7, mesinM, -0.4, 1.6, 0, g); box(0.6, 0.45, 0.6, mat(0xd8261f, {roughness: 0.5}), 0.5, 1.58, 0, g);
    }
    // the truck park: a stall per dock's truck, painted yellow, and its sign
    for (const xp of Object.values(UJB.parkir)) for (const o of [-1.9, 1.9]) box(0.12, 0.02, 11, kuningM, xp + o, 0.005, UJB.zParkir - 1.5);
    papanTeks('PARKIR TRUK', '#0455b5', -11, 3, UJB.zParkir - 1.5, 4);
    papanTeks('AIR COMPRESSOR', '#0f1b33', (UJB.kompresor[0][0] + UJB.kompresor[1][0]) / 2, 2.2, UJB.kompresor[0][1] + 3.6, 4.2);  // beside the units, not over them
    // a few trees around the office and along the road, as in the photo
    const daun = mat(0x3f7d3a, {roughness: 0.9}), batang = mat(0x6b4a2b);
    for (const [x, z, s] of [[-43, -8, 1], [-42, 4, 1.1], [-35, -6, 0.9], [-33, 6, 1.2], [-44, 10, 0.9], [-38, 9, 1], [X_JALAN - 8, -40, 1.3], [X_JALAN - 8, -10, 1.1], [X_JALAN - 8, 20, 1.2], [20, -58, 1]]) {
      box(0.3 * s, 2.4 * s, 0.3 * s, batang, x, 1.2 * s, z);
      const d = new THREE.Mesh(new THREE.SphereGeometry(1.9 * s, 12, 10), daun); d.position.set(x, 3.4 * s, z); d.castShadow = true; scene.add(d);
    }
  }

  // the name board over the dock: SPBE name, Pertamina and PERTA logos (drawn again as each logo loads)
  let papan = null;
  const logo = ['pertamina-logo.png', 'perta-logo.png'].map((f) => { const i = new Image(); i.onload = () => papan?.ulang(); i.src = assetBase + f; return i; });
  // the BPT twins' banner (tools/spanduk.py): logos right-aligned [Pertamina] [PERTA], the name shrunk to fit beside
  // them, never cut or drawn over a logo; a red-to-blue rule along the bottom
  papan = kanvas(2048, 256, (g, w, h) => {
    g.fillStyle = '#fff'; g.fillRect(0, 0, w, h);
    const gr = g.createLinearGradient(0, 0, w, 0); gr.addColorStop(0, '#e5262b'); gr.addColorStop(1, '#0455b5');
    g.fillStyle = gr; g.fillRect(0, 232, w, 24);
    let x = 1990;
    for (const [im, hh] of [[logo[1], 128], [logo[0], 92]]) {
      if (!im.complete || !im.naturalWidth) continue;
      const ww = (im.naturalWidth * hh) / im.naturalHeight; x -= ww; g.drawImage(im, x, 116 - hh / 2, ww, hh); x -= 56;
    }
    let teks = nama.toUpperCase(); if (!/^SPBE\b/.test(teks)) teks = 'SPBE ' + teks;
    g.fillStyle = '#0455b5'; g.textBaseline = 'middle';
    let fs = 120; do g.font = `800 ${fs}px Inter, Arial, sans-serif`; while (g.measureText(teks).width > x - 110 && --fs > 40);
    g.fillText(teks, 64, 120);
  });
  const papanM = new THREE.Mesh(new THREE.PlaneGeometry(20, 2.5), new THREE.MeshBasicMaterial({map: papan.t}));
  papanM.position.set(0, 9.6, -12.27); papanM.rotation.y = Math.PI; scene.add(papanM);
  box(20.4, 2.8, 0.15, mat(0xffffff), 0, 9.6, -12.15);
  for (const x of [-8, 8]) box(0.2, 1.9, 0.2, biru, x, 8.5, -12.15);  // the board's posts on the beam

  // ---------- conveyors ----------
  const rantai = mat(0x3a3f47, {roughness: 0.6, metalness: 0.3}), rel = mat(0xb8bec8, {roughness: 0.3, metalness: 0.8}), kaki = mat(0x2a2e35);
  function pita(j, s0, s1, lebar, y, m, tinggi = 0.06) {  // a strip along a path
    const pos = [], idx = [];
    const n = Math.max(2, Math.ceil((s1 - s0) / 0.1));
    for (let i = 0; i <= n; i++) {
      const s = s0 + ((s1 - s0) * i) / n, p = j.at(s), q = j.at(s + 0.01);
      const dx = q.x - p.x, dz = q.z - p.z, l = Math.hypot(dx, dz) || 1, nx = -dz / l, nz = dx / l;
      for (const [o, yy] of [[-lebar / 2, y], [lebar / 2, y], [-lebar / 2, y - tinggi], [lebar / 2, y - tinggi]]) pos.push(p.x + nx * o, yy, p.z + nz * o);
      if (i) { const b = (i - 1) * 4, c = i * 4; idx.push(b, c, b + 1, b + 1, c, c + 1, b + 2, b, c + 2, c + 2, b, c, b + 1, c + 1, b + 3, b + 3, c + 1, c + 3); }
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); geo.setIndex(idx); geo.computeVertexNormals();
    const m2 = new THREE.Mesh(geo, m); m2.castShadow = m2.receiveShadow = true; m2.material.side = THREE.DoubleSide; scene.add(m2); return m2;
  }
  function geser(j, off) {  // a path offset sideways (for the loop's rails)
    return {at: (s) => { const p = j.at(s), q = j.at(s + 0.01), dx = q.x - p.x, dz = q.z - p.z, l = Math.hypot(dx, dz) || 1; return {x: p.x - (dz / l) * off, z: p.z + (dx / l) * off}; }};
  }
  // the loop chain, broken at the basin
  for (const [a, b] of [[S_BAK[1], LOOP.len + S_BAK[0]]]) {
    pita(LOOP, a, b, 0.34, BELT_Y, rantai);
    for (const o of [-0.24, 0.24]) pita(geser(LOOP, o), a, b, 0.03, BELT_Y + 0.16, rel, 0.03);
    for (const o of [-0.2, 0.2]) pita(geser(LOOP, o), a, b, 0.06, BELT_Y - 0.06, kaki, 0.12);
    for (let s = a; s < b; s += 1.6) { const p = LOOP.at(s); box(0.08, BELT_Y - 0.12, 0.08, kaki, p.x, (BELT_Y - 0.12) / 2, p.z); }
  }
  // leak test basin: an open steel tub of water under the gap in the chain (bottom, four walls, water)
  const bakM = mat(0x7c8796, {metalness: 0.5, roughness: 0.4}), bakP = Math.abs(BAK.z0 - BAK.z1) + 0.5, bakZ = (BAK.z0 + BAK.z1) / 2;
  box(1.1, 0.06, bakP, bakM, 12, 0.15, bakZ);
  for (const o of [-0.52, 0.52]) box(0.06, 0.62, bakP, bakM, 12 + o, 0.43, bakZ);
  for (const o of [-bakP / 2, bakP / 2]) box(1.1, 0.62, 0.06, bakM, 12, 0.43, bakZ + o);
  for (const z of [-1, 0, 1]) for (const o of [-0.45, 0.45]) box(0.06, 0.15, 0.06, kaki, 12 + o, 0.07, bakZ + z * (bakP / 2 - 0.1));
  const air = new THREE.Mesh(new THREE.BoxGeometry(0.98, 0.04, bakP - 0.1),
    new THREE.MeshStandardMaterial({color: 0x4aa3df, transparent: true, opacity: 0.55, roughness: 0.05, metalness: 0.1}));
  air.position.set(12, 0.7, bakZ); scene.add(air);
  for (const z of [BAK.z0 + 0.2, BAK.z1 - 0.2]) box(0.5, 0.04, 0.12, rel, 12, BELT_Y - 0.25, z);

  // roller line: blue frame, grey rollers (a striped texture)
  const roll = kanvas(64, 64, (g, w, h) => { g.fillStyle = '#9aa3ae'; g.fillRect(0, 0, w, h); g.fillStyle = '#e4e8ee'; g.fillRect(0, 8, w, 26); g.fillStyle = '#6c7480'; g.fillRect(0, 44, w, 6); });
  roll.t.wrapS = roll.t.wrapT = THREE.RepeatWrapping;
  function lintasan(j, lebar = 0.5) {
    const a = j.at(0), b = j.at(j.len), dx = b.x - a.x, dz = b.z - a.z, L = j.len, cx = (a.x + b.x) / 2, cz = (a.z + b.z) / 2;
    const g = new THREE.Group(); g.position.set(cx, 0, cz); g.rotation.y = Math.atan2(dx, dz);
    const t = roll.t.clone(); t.needsUpdate = true; t.repeat.set(1, L / 0.11); tekstur.push(t);
    const atas = new THREE.Mesh(new THREE.BoxGeometry(lebar, 0.04, L), new THREE.MeshStandardMaterial({map: t, roughness: 0.4, metalness: 0.5}));
    atas.position.y = BELT_Y - 0.02; atas.receiveShadow = true; g.add(atas);
    for (const o of [-lebar / 2 - 0.04, lebar / 2 + 0.04]) box(0.07, 0.14, L, biru, o, BELT_Y - 0.03, 0, g);
    for (let z = -L / 2 + 0.3; z < L / 2; z += 1.4) for (const o of [-lebar / 2, lebar / 2]) box(0.06, BELT_Y - 0.1, 0.06, biru, o, (BELT_Y - 0.1) / 2, z, g);
    scene.add(g);
  }
  for (const m of [...MASUK, ...KELUAR]) { lintasan(m.jalur); lintasan(m.tolak, 0.6); }

  // ---------- screens: the PERTA PAS scales and the filling scales ----------
  function layar(w = 256, h = 128) {
    let teks = '0,00 kg', warna = '#ffffff', ket = '';
    const k = kanvas(w, h, (g) => {
      g.fillStyle = '#2b5ea8'; g.fillRect(0, 0, w, h);
      g.fillStyle = 'rgba(255,255,255,.7)'; g.font = '600 15px Inter, Arial'; g.fillText('PERTA PAS', 12, 22);
      g.fillStyle = warna; g.font = '700 46px Inter, Arial'; g.textAlign = 'center'; g.fillText(teks, w / 2, h / 2 + 18);
      if (ket) { g.font = '700 16px Inter, Arial'; g.fillText(ket, w / 2, h - 12); }
      g.textAlign = 'left';
    });
    return {t: k.t, set(t2, c = '#ffffff', kk = '') { if (t2 === teks && c === warna && kk === ket) return; teks = t2; warna = c; ket = kk; k.ulang(); }};
  }
  const lampuMat = () => new THREE.MeshStandardMaterial({color: 0x3a3f47, emissive: 0x000000, roughness: 0.4});
  function timbangan(x, sisi) {  // a PERTA PAS scale on the line at x: weigh plate, and beside it a post, white box, screen (facing south, the camera) and stack light
    box(0.5, 0.05, 0.55, mat(0x4d5562, {metalness: 0.5}), x, BELT_Y - 0.07, Z_SKALA);
    const g = new THREE.Group(); g.position.set(x + sisi * 0.62, 0, Z_SKALA + 0.6);
    box(0.08, 1.25, 0.08, mat(0x16181c), 0, 0.62, 0, g);
    box(0.42, 0.56, 0.22, mat(0xf5f6f8, {roughness: 0.4}), 0, 1.45, 0, g);
    const l = layar();
    const s = new THREE.Mesh(new THREE.PlaneGeometry(0.32, 0.18), new THREE.MeshBasicMaterial({map: l.t})); s.position.set(0, 1.42, 0.115); g.add(s);
    const lm = lampuMat();
    const lp = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, 0.16, 12), lm); lp.position.set(0.12, 1.82, 0); g.add(lp);
    scene.add(g);
    // the pusher (Abel 2026-11-30, as in the film): a pneumatic arm on the far side that pushes a rejected cylinder off the
    // line onto the reject table; `dorong(ext)` sets how far its plate is out (0 = home, beside the line)
    const oranye = mat(0xf08a24, {roughness: 0.45});
    box(0.1, BELT_Y + 0.1, 0.1, mat(0x2a2e35), x + sisi * 0.72, (BELT_Y + 0.1) / 2, Z_SKALA);
    box(0.36, 0.15, 0.15, oranye, x + sisi * 0.72, BELT_Y + 0.17, Z_SKALA);
    const batang = box(1, 0.04, 0.04, rel, 0, BELT_Y + 0.17, Z_SKALA), pelat = box(0.04, 0.24, 0.34, mat(0x5b6270, {metalness: 0.5}), 0, BELT_Y + 0.17, Z_SKALA);
    const dorong = (ext) => {
      const xp = x + sisi * (0.4 - ext), xa = x + sisi * 0.54;
      pelat.position.x = xp; batang.position.x = (xp + xa) / 2; batang.scale.x = Math.max(0.01, Math.abs(xa - xp));
    };
    dorong(0);
    return {l, dorong, ext: 0, lampu(w) { lm.color.set(w || 0x3a3f47); lm.emissive.set(w || 0x000000); lm.emissiveIntensity = w ? 0.9 : 0; }};
  }
  // the post and the pusher stand on the side away from the reject table
  for (const m of MASUK) m.tb = timbangan(m.x, m.x < -6 ? 1 : -1);
  for (const k of KELUAR) k.tb = timbangan(k.x, k.x > 6 ? -1 : 1);

  const birutua = mat(0x1d55b8, {roughness: 0.6}), hitam = mat(0x15171b, {roughness: 0.5}), pink = mat(0xd98aa8, {roughness: 0.5});
  for (const f of PENGISI) {
    box(0.55, 1.5, 0.45, birutua, f.x, 0.75, f.z + 0.75);
    box(0.6, 0.4, 0.5, hitam, f.x, 1.7, f.z + 0.72);
    f.l = layar(192, 112);
    const s = new THREE.Mesh(new THREE.PlaneGeometry(0.36, 0.21), new THREE.MeshBasicMaterial({map: f.l.t})); s.position.set(f.x, 1.72, f.z + 0.465); s.rotation.y = Math.PI; scene.add(s);
    box(0.46, 0.06, 0.46, mat(0x30343b, {metalness: 0.6}), f.x, 0.62, f.z);
    box(0.5, 0.58, 0.05, hitam, f.x, 0.3, f.z + 0.2);
    const selang = new THREE.Mesh(new THREE.TubeGeometry(new THREE.QuadraticBezierCurve3(new THREE.Vector3(f.x + 0.18, 1.2, f.z + 0.5), new THREE.Vector3(f.x + 0.3, 1.25, f.z), new THREE.Vector3(f.x + 0.05, 1.05, f.z - 0.02)), 12, 0.018, 6), hitam);
    scene.add(selang);
    box(0.06, 2.6, 0.06, pink, f.x, 3.3, f.z + 0.75);  // gas supply drop from the overhead header
  }
  box(18.2, 0.12, 0.12, pink, 0, 4.6, PENGISI[0].z + 0.75);

  // ---------- cylinders (instanced) ----------
  const profil = [[0, 0], [0.1, 0], [0.12, 0.015], [0.14, 0.06], [0.14, 0.25], [0.125, 0.3], [0.08, 0.335], [0.03, 0.345], [0, 0.345]].map(([r, y]) => new THREE.Vector2(r, y));
  const geoBadan = new THREE.LatheGeometry(profil, 20);
  const geoKerah = new THREE.CylinderGeometry(0.085, 0.085, 0.1, 16, 1, true); geoKerah.translate(0, 0.39, 0);
  // the yellow seal cap stands above the collar's rim (0,44 m): inside it, the cap showed only from straight above and
  // sealed cylinders looked unsealed (Abel 2026-11-30)
  const geoSegel = new THREE.CylinderGeometry(0.05, 0.055, 0.07, 14); geoSegel.translate(0, 0.465, 0);
  const geoKetok = new THREE.CylinderGeometry(0.052, 0.056, 0.07, 14); geoKetok.translate(0, 0.43, 0);
  const hijau = new THREE.MeshStandardMaterial({color: 0x63b844, roughness: 0.55});
  const hijauKerah = new THREE.MeshStandardMaterial({color: 0x58a83c, roughness: 0.55, side: THREE.DoubleSide});
  const kuning = new THREE.MeshStandardMaterial({color: 0xf2c200, roughness: 0.5});
  const kuningKetok = new THREE.MeshStandardMaterial({color: 0xc99700, roughness: 0.6});
  function kelompok(n, induk = scene, segel = false) {
    const ms = [new THREE.InstancedMesh(geoBadan, hijau, n), new THREE.InstancedMesh(geoKerah, hijauKerah, n)];
    if (segel) ms.push(new THREE.InstancedMesh(geoKetok, kuningKetok, n));  // the load truck's cargo is sealed too
    for (const m of ms) { m.castShadow = true; m.receiveShadow = true; m.count = 0; m.frustumCulled = false; induk.add(m); }
    return ms;
  }
  const M4 = new THREE.Matrix4(), NOL = new THREE.Matrix4().makeScale(0, 0, 0);
  function isiStatis(ms, titik) {
    titik.forEach((p, i) => { M4.makeRotationY(p[3] || 0).setPosition(p[0], p[1], p[2]); for (const m of ms) m.setMatrixAt(i, M4); });
    for (const m of ms) { m.count = titik.length; m.instanceMatrix.needsUpdate = true; }
  }
  // stock inside the loop
  const stok = [];
  const r0 = rng(seed ^ 0x51);
  for (const [x0, z0, nx, nz] of [[-8.6, -2.6, 22, 7], [-2.6, 0.9, 14, 4]]) for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) stok.push([x0 + i * 0.32 + (j % 2) * 0.1, 0, z0 + j * 0.34, r0() * 6]);
  for (const [x0, z0, nx, nz] of [[3, -2.6, 18, 5]]) for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) stok.push([x0 + i * 0.32, 0, z0 + j * 0.34, r0() * 6]);
  isiStatis(kelompok(stok.length), stok);

  // trucks: red cab facing north, flatbed with rails; cargo drawn as a grid on the bed. Side boards: the BPT twins' truck
  // board (truck_board_pso.png: Pertamina left, ELPIJI right) with its green panel repainted for an LPG agent
  const merah = mat(0xd8261f, {roughness: 0.45});
  let papanTruk = null;
  const pso = new Image(); pso.onload = () => papanTruk?.ulang(); pso.src = assetBase + 'truck_board_pso.png';
  papanTruk = kanvas(2800, 700, (c, w, h) => {
    if (pso.complete && pso.naturalWidth) c.drawImage(pso, 0, 0, w, h);
    c.fillStyle = '#c1d137'; c.fillRect(590, 0, 1620, h);
    c.fillStyle = '#111'; c.textAlign = 'center'; c.textBaseline = 'middle';
    c.font = '800 190px Inter, Arial, sans-serif'; c.fillText('AGEN LPG 3 KG', 1400, 290);
    // shrunk to fit the green panel, so no letter falls on the white logo panels (Abel 2026-11-30)
    let fs = 92; do c.font = `700 ${fs}px Inter, Arial, sans-serif`; while (c.measureText('HANYA UNTUK MASYARAKAT MISKIN').width > 1480 && --fs > 40);
    c.fillText('HANYA UNTUK MASYARAKAT MISKIN', 1400, 500); c.textAlign = 'left';
  });
  // a truck's trips (Abel 2026-11-30, through the gate since 2026-12-07, one lane since 2026-12-08): out of the dock
  // forward, west along the lane to the out stop line (`pergi`), on through the gate and away (`jauh`); the next one comes
  // along the lane to the in stop line (`datang`), through the gate past its dock (`masuk`) and backs in (`mundur`)

  function rute(x) {
    const J = GERBANG.jalur, r = -27 - J;  // the turns leave the lane's middle and end on the dock's line at z -27
    return {
      pergi: new Jalur([garis([x, Z_PARKIR], [x, -27]), {c: [x - r, -27], r, a0: 0, a1: -Math.PI / 2}, garis([x - r, J], [HENTI_KELUAR, J])]),
      // Ujung Berung: out through the entrance, a turn onto the public road (driving on the left) and away along it; in
      // along its other side and a turn into the entrance
      jauh: ujb ? new Jalur([garis([HENTI_KELUAR, J], [X_JALAN + 2 + BELOK, J]), {c: [X_JALAN + 2 + BELOK, J + BELOK], r: BELOK, a0: -Math.PI / 2, a1: -Math.PI},
        garis([X_JALAN + 2, J + BELOK], [X_JALAN + 2, J + 70])])
        : new Jalur([garis([HENTI_KELUAR, J], [X_LUAR, J])]),
      datang: ujb ? new Jalur([garis([X_JALAN - 2, J + 70], [X_JALAN - 2, J + BELOK]), {c: [X_JALAN - 2 + BELOK, J + BELOK], r: BELOK, a0: Math.PI, a1: 1.5 * Math.PI},
        garis([X_JALAN - 2 + BELOK, J], [HENTI_MASUK, J])])
        : new Jalur([garis([X_LUAR, J], [HENTI_MASUK, J])]),
      masuk: new Jalur([garis([HENTI_MASUK, J], [x + r + 5, J])]),
      // Ujung Berung (Abel 2026-12-21): through the gate a truck turns into the park across the lane and waits its turn
      // (`antri`), then drives on round a U-turn, back onto the lane and to its dock; R 4 m turns
      ...(ujb && (() => {
        const xp = UJB.parkir[x], zp = UJB.zParkir, R = 4, zU = zp - 6;
        return {
          keParkir: new Jalur([garis([HENTI_MASUK, J], [xp - R, J]), {c: [xp - R, J - R], r: R, a0: Math.PI / 2, a1: 0}, garis([xp, J - R], [xp, zp])]),
          dariParkir: new Jalur([garis([xp, zp], [xp, zU]), {c: [xp + R, zU], r: R, a0: Math.PI, a1: 2 * Math.PI}, garis([xp + 2 * R, zU], [xp + 2 * R, J - R]),
            {c: [xp + 3 * R, J - R], r: R, a0: Math.PI, a1: Math.PI / 2}, garis([xp + 3 * R, J], [x + r + 5, J])]),
        };
      })()),
      mundur: new Jalur([garis([x + r + 5, J], [x + r, J]), {c: [x + r, -27], r, a0: -Math.PI / 2, a1: -Math.PI},
        garis([x, -27], [x, Z_PARKIR])]),
    };
  }
  function truk(x, segel = false) {
    const g = new THREE.Group(); g.position.set(x, 0, Z_PARKIR);
    box(2.5, 0.25, 6.2, mat(0x2a2e35), 0, 0.95, 0, g);
    for (const o of [-1.22, 1.22]) box(0.08, 0.9, 6.2, merah, o, 1.5, 0, g);
    box(2.5, 0.9, 0.08, merah, 0, 1.5, -3.06, g);
    box(2.5, 2.1, 1.9, merah, 0, 1.75, -4.2, g);
    box(2.3, 0.7, 0.05, mat(0x1a2433, {roughness: 0.1}), 0, 2.2, -5.16, g);
    for (const [zx, zz] of [[-1.1, -4], [1.1, -4], [-1.1, 1.5], [1.1, 1.5], [-1.1, 2.5], [1.1, 2.5]]) {
      const r = new THREE.Mesh(new THREE.CylinderGeometry(0.45, 0.45, 0.32, 18), mat(0x16181c)); r.rotation.z = Math.PI / 2; r.position.set(zx, 0.45, zz); r.castShadow = true; g.add(r);
    }
    for (const o of [-1.27, 1.27]) { const p = new THREE.Mesh(new THREE.PlaneGeometry(3.2, 0.8), new THREE.MeshBasicMaterial({map: papanTruk.t})); p.position.set(o, 1.5, 0.3); p.rotation.y = o > 0 ? Math.PI / 2 : -Math.PI / 2; g.add(p); }
    scene.add(g);
    // its own materials, so it can fade in and out at the road's ends without fading the other truck or the building
    const bahan = [];
    g.traverse((m) => { if (m.material) { m.material = m.material.clone(); m.material.transparent = true; bahan.push(m.material); } });
    const titik = [];  // on the bed, in the truck's own frame
    for (let l = 0; l < 2; l++) for (let i = 0; i < 7; i++) for (let j = 0; j < 16; j++) titik.push([-1.0 + i * 0.33, 1.08 + l * 0.44, -2.7 + j * 0.34, (i * 7 + j) % 6]);
    const ms = kelompok(titik.length, g, segel);
    for (const m of ms) { m.material = m.material.clone(); m.material.transparent = true; bahan.push(m.material); }
    return {x, g, ms, titik, bahan, pudar(a) { if (a === this.a) return; this.a = a; g.visible = a > 0.01; for (const m of bahan) { m.opacity = a; m.depthWrite = a > 0.99; } }, n: -1, keadaan: 'parkir', rute: rute(x), j: null, s: 0, jeda: 0,
      tampil(f) { const n = Math.round(f * titik.length); if (n !== this.n) { this.n = n; isiStatis(this.ms, titik.slice(0, n)); } }};
  }
  const trukBongkar = truk(-6), trukMuat = truk(6, true), TRUK = [trukBongkar, trukMuat];
  // Ujung Berung (Abel 2026-12-20): a sign over each truck's cab, its plate, driver and company (SIMULASI)
  if (ujb) for (const t of TRUK) {
    t.papan = kanvas(512, 240, (g, w, h) => {
      g.fillStyle = 'rgba(255,255,255,.55)'; g.beginPath(); g.roundRect(4, 4, w - 8, h - 8, 22); g.fill();
      g.fillStyle = '#111'; g.beginPath(); g.roundRect(40, 14, w - 80, 90, 12); g.fill();
      g.textAlign = 'center'; g.textBaseline = 'middle';
      const pas = (teks, fs, berat) => { do g.font = `${berat} ${fs}px Inter, Arial, sans-serif`; while (g.measureText(teks).width > w - 40 && --fs > 16); };
      g.fillStyle = '#fff'; pas(t.plat || '', 72, 800); g.fillText(t.plat || '', w / 2, 62);
      g.fillStyle = '#0f1b33'; pas(t.sopir || '', 54, 800); g.fillText(t.sopir || '', w / 2, 148);
      g.fillStyle = '#374151'; pas(t.pt || '', 44, 700); g.fillText(t.pt || '', w / 2, 206);
    });
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({map: t.papan.t, depthTest: false, transparent: true, opacity: 0.9}));  // see-through (Abel 2026-12-21)
    // large enough to read from the opening view (Abel 2026-12-20)
    sp.scale.set(7.2, 3.375, 1); sp.position.set(0, 6, -3); sp.renderOrder = 3; t.g.add(sp);
  }
  const LAJU = {datang: 12, jauh: 12, masuk: 6, pergi: 6, mundur: 2.4, keParkir: 6, dariParkir: 6};
  // drive a truck one step along its trip; at a trip's end it waits at a gate, goes on to the next trip or parks
  function jalankan(t, dt) {
    if (!LAJU[t.keadaan]) return;
    const batas = t.tahan ?? t.j.len, sisa = batas - t.s;  // tahan: a stop part-way (Ujung Berung's truck in the gate)
    t.v = Math.min(LAJU[t.keadaan], (t.v || 0) + dt * 3, Math.max(0.6, sisa * 0.7));  // speeds up, slows to its stop
    t.s = Math.min(batas, t.s + t.v * dt);
    const p = t.j.at(t.s), q = t.j.at(Math.min(t.j.len, t.s + 0.05)), p0 = t.j.at(Math.max(0, t.s - 0.05));
    let dx = q.x - p0.x, dz = q.z - p0.z;
    if (t.keadaan === 'mundur') { dx = -dx; dz = -dz; }  // backing: the cab points away from the motion
    t.g.position.set(p.x, 0, p.z);
    // fades out over the access lane's last 25 m and in over its first 25 m: no truck popping at the end (Abel 2026-11-30)
    t.pudar(t.keadaan === 'jauh' ? Math.min(1, Math.max(0, (t.j.len - t.s) / 25)) : t.keadaan === 'datang' ? Math.min(1, t.s / 25) : 1);
    if (dx || dz) t.g.rotation.y = Math.atan2(-dx, -dz);
    if (t.s < t.j.len) return;
    t.s = 0; t.v = 0;
    if (t.keadaan === 'pergi') { t.keadaan = 'gerbangKeluar'; gerbang.keluar.mulai(t); }
    else if (t.keadaan === 'jauh') { t.keadaan = 'luar'; t.jeda = 2 + acak() * 5; t.pudar(0); t.baru(); t.kunj = null; }
    else if (t.keadaan === 'datang') { t.keadaan = 'gerbangMasuk'; gerbang.masuk.mulai(t); }
    else if (t.keadaan === 'masuk' || t.keadaan === 'dariParkir') { t.keadaan = 'mundur'; t.j = t.rute.mundur; }
    else if (t.keadaan === 'keParkir') { t.keadaan = 'antri'; t.antri = 8 + acak() * 10; }
    else { t.keadaan = 'parkir'; t.g.rotation.y = 0; t.pudar(1); }
  }
  const trip = (t, k) => { t.keadaan = k; t.j = t.rute[k]; t.s = 0; t.v = 0; };
  // one truck moves in the yard at a time (the backing arcs cross the out lane), so none drives through another
  const halamanSibuk = (t0) => TRUK.some((t) => t !== t0 && (['masuk', 'keParkir', 'dariParkir', 'mundur', 'pergi', 'gerbangKeluar'].includes(t.keadaan) || t.tahan != null));
  // the gate's one lane is used in turns (Abel 2026-12-08): none comes in while one is on its way out, none leaves its dock
  // while one comes in
  const LAJUR_MASUK = ['datang', 'gerbangMasuk'], LAJUR_KELUAR = ['pergi', 'gerbangKeluar', 'jauh'];
  const lajurDipakai = (t0, ks) => TRUK.some((t) => t !== t0 && ks.includes(t.keadaan));
  const DI_DALAM = ['masuk', 'keParkir', 'antri', 'dariParkir', 'mundur', 'parkir', 'pergi', 'gerbangKeluar'];
  const TRIP_MASUK = ujb ? 'keParkir' : 'masuk';  // the trip a truck starts through the gate
  // sample plates and drivers (SIMULASI): nothing here is a real vehicle or person
  const HURUF = 'ABCDEFGHJKLMNPRSTUVWXYZ', WILAYAH = ['D', 'D', 'D', 'Z', 'E', 'T', 'B', 'F'];
  const NAMA = ['Asep S.', 'Dedi K.', 'Ujang R.', 'Yayan H.', 'Rudi P.', 'Agus W.', 'Cecep M.', 'Iwan S.', 'Dadang T.', 'Hendra G.'];
  const platBaru = () => `${WILAYAH[Math.floor(acak() * WILAYAH.length)]} ${1000 + Math.floor(acak() * 8999)} ${HURUF[Math.floor(acak() * 23)]}${HURUF[Math.floor(acak() * 23)]}`;
  const sopirBaru = () => NAMA[Math.floor(acak() * NAMA.length)];
  const PT = ['PT Sumber Gas Priangan', 'PT Mitra Elpiji Sejahtera', 'CV Cahaya Gas Mandiri', 'PT Agen Gas Ujungberung', 'CV Sinar LPG Utama', 'PT Karya Energi Bandung'];
  const identitas = (t) => { t.plat = platBaru(); t.sopir = sopirBaru(); t.pt = PT[Math.floor(acak() * PT.length)]; t.papan?.ulang(); };
  trukBongkar.baru = () => { muatan = 1; identitas(trukBongkar); };  // the next unload truck comes full
  trukMuat.baru = () => { isiTruk = 0; identitas(trukMuat); };          // the next load truck comes empty

  // the gate: in (loop -> RFID + plate -> Face ID at the post -> APD ticked -> barrier up) and out (RFID + plate -> barrier
  // up). About 1 in 12 arrivals is held (a plate that doesn't match the tag, or a face that doesn't match the crew) until
  // the gate keeper allows it with a reason; the logbook keeps each visit's in and out time
  // 1 and 4 are the driver's walk to the post's window and back (drawn in the frame loop)
  const LANGKAH_MASUK = [['Kamera plat (RFID terbaca saat mendekat)', 1.6], [ujb ? 'AMT turun, gate keeper datang ke tablet' : 'AMT turun ke pos', 2.4], ['Face ID AMT', 3], ['Centang APD', 2.2], ['AMT kembali ke truk', 2.4]];
  const logbook = [];
  const jam = () => new Date(mulaiJam + stat.t * 1000).toLocaleTimeString('id-ID', {hour: '2-digit', minute: '2-digit'});
  const gerbang = {
    masuk: {truk: null, langkah: 0, t: 0, hold: -1, holdT: 0, palang,
      mulai(t) { Object.assign(this, {truk: t, langkah: 0, t: 0, hold: !asli && acak() < 0.08 ? (acak() < 0.5 ? 0 : 2) : -1, holdT: 0}); },
      langkah1(dt) {
        const t = this.truk;
        if (!t) return;
        if (this.langkah < LANGKAH_MASUK.length) {
          if (this.langkah === this.hold) {  // HOLD: the gate keeper looks, then allows it with a reason
            if ((this.holdT += dt) === dt) stat.hold++;
            if (this.holdT < 6) return;
            this.hold = -1;
          }
          if (ujb && this.langkah === 2 && pj.tahap !== 'temu') return;  // Face ID once the gate keeper stands at the tablet
          if ((this.t += dt) >= LANGKAH_MASUK[this.langkah][1]) { this.langkah++; this.t = 0; }
          return;
        }
        if (halamanSibuk(t)) return;  // passed; waits for the yard
        if (this.palang.buka < 0.98) return;
        stat.masukGate++; logbook.unshift({plat: t.plat, masuk: jam(), keluar: null}); logbook.length = Math.min(logbook.length, 6);
        trip(t, TRIP_MASUK); this.truk = null;
      },
      buka() { const t = this.truk; return t && this.langkah >= LANGKAH_MASUK.length && !halamanSibuk(t) || TRUK.some((x) => x.keadaan === TRIP_MASUK && x.s < 12); }},
    keluar: {truk: null, t: 0, langkah: '', palang,
      mulai(t) { this.truk = t; this.t = 0; this.langkah = 'baca'; },
      langkah1(dt) {
        const t = this.truk;
        if (!t || (this.t += dt) < 1.6 || this.palang.buka < 0.98) return;
        if (!ujb) { this.lepas(); trip(t, 'jauh'); return; }
        // Ujung Berung (Abel 2026-12-20): the barrier opens first, the truck rolls into the gate and stops there for the
        // gate keeper's check from the tangga (its CCTV) and the papers; the gate keeper lets it go (lepas)
        if (this.langkah === 'baca') { trip(t, 'jauh'); t.tahan = HENTI_KELUAR - GERBANG.x; this.langkah = 'maju'; }
        else if (this.langkah === 'maju' && t.s >= t.tahan - 0.01) this.langkah = 'cek';
      },
      lepas() {
        const t = this.truk;
        stat.keluarGate++; const v = logbook.find((x) => x.plat === t.plat && !x.keluar); if (v) v.keluar = jam();
        t.tahan = null; this.truk = null; this.langkah = '';
      },
      buka() { return (this.truk && this.t >= 1.6) || TRUK.some((x) => x.keadaan === 'jauh' && x.s < 12); }},
  };

  // real trucks (Abel 2026-12-21, spec 2026-12-21-spbe-foto-gate-twin): with dataAsli(true) a truck comes only for a gate
  // visit (`kunjungan`), RECEIVING the unload truck, DISPATCH and OWNER the load truck. One visit per truck inside, the rest wait on
  // the road (`antreAsli`, in the order they came); a truck leaves its dock once its visit is closed or gone, and a visit
  // closed before its truck got in still drives in first. The first list puts the trucks inside at their docks at once,
  // so no truck ever appears mid-road. Plates, drivers and companies come from the server: canvas text and textContent only
  let asli = false, awalAsli = true;
  const KUNJ = new Map(), antreAsli = {RECEIVING: [], DISPATCH: []};
  const flowTruk = (t) => (t === trukMuat ? 'DISPATCH' : 'RECEIVING');
  const flowDari = (v) => (v.flow === 'RECEIVING' ? 'RECEIVING' : 'DISPATCH');  // OWNER: a cylinder truck, never bulk
  const terbuka = (v) => !!v && v.state === 'IN_SITE';
  const teks = (s, n) => (typeof s === 'string' ? s.slice(0, n) : '');
  const kunjSelesai = (t) => !!t.kunj && !terbuka(KUNJ.get(t.kunj));
  const dipakai = (id) => TRUK.some((t) => t.kunj === id) || antreAsli.RECEIVING.includes(id) || antreAsli.DISPATCH.includes(id);
  function pakai(t, v) { t.kunj = v.id; t.plat = teks(v.plate, 20) || '-'; t.sopir = teks(v.driver_name, 100) || '-'; t.pt = teks(v.company_name, 100); t.papan?.ulang(); }
  // a truck taken off whatever it was doing: at its dock, or away and unseen
  function taruh(t, diDok) {
    if (gerbang.masuk.truk === t) gerbang.masuk.truk = null;
    if (gerbang.keluar.truk === t) { gerbang.keluar.truk = null; gerbang.keluar.langkah = ''; }
    Object.assign(t, {tahan: null, s: 0, v: 0, kunj: null});
    if (diDok) { t.keadaan = 'parkir'; t.g.position.set(t.x, 0, Z_PARKIR); t.g.rotation.y = 0; t.pudar(1); }
    else { t.keadaan = 'luar'; t.jeda = 0; t.pudar(0); }
  }
  function dataAsli(a) {
    a = !!a;
    if (a === asli) return;
    asli = a; awalAsli = true; KUNJ.clear(); antreAsli.RECEIVING.length = 0; antreAsli.DISPATCH.length = 0;
    for (const t of TRUK) t.kunj = null;
  }
  // `penuh`: a full read (no cursor), so a known visit missing from it was deleted (Hapus data simulasi)
  function kunjungan(daftar, penuh = false) {
    if (!asli || !Array.isArray(daftar)) return;
    const baru = daftar.filter((v) => v && typeof v.id === 'string' && typeof v.state === 'string')
      .sort((a, b) => String(a.gate_in_at || '').localeCompare(String(b.gate_in_at || '')));
    if (penuh) {
      const ada = new Set(baru.map((v) => v.id));
      for (const id of [...KUNJ.keys()]) if (!ada.has(id)) KUNJ.delete(id);
    }
    const awal = awalAsli; awalAsli = false;
    for (const v of baru) {
      const kenal = KUNJ.has(v.id); KUNJ.set(v.id, v);
      if (!kenal && !awal && terbuka(v) && !dipakai(v.id)) antreAsli[flowDari(v)].push(v.id);
    }
    if (!awal) return;
    for (const t of TRUK) {
      const di = baru.filter((v) => terbuka(v) && flowDari(v) === flowTruk(t));
      taruh(t, di.length > 0);
      if (di.length) pakai(t, di[0]);
      antreAsli[flowTruk(t)].push(...di.slice(1).map((v) => v.id));
    }
  }
  // the gate panel's logbook in data mode: the newest real visits
  const jamIso = (s) => (typeof s === 'string' && s.length >= 16 ? s.slice(11, 16) : '');
  const logAsli = () => [...KUNJ.values()].filter((v) => v.gate_in_at)
    .sort((a, b) => String(b.gate_in_at).localeCompare(String(a.gate_in_at)))
    .map((v) => ({plat: teks(v.plate, 20) || '-', masuk: jamIso(v.gate_in_at), keluar: jamIso(v.gate_out_at) || (v.state === 'CANCELLED' ? 'batal' : '')}));
  // each device's lamp from where its truck is: an RFID pole reads over the last 12 m before the stop line, a plate camera
  // once the truck stands there, the Face ID while the driver is at the tablet
  const sisaJalan = (t) => t.j.len - t.s;
  const bacaRfid = (t, k) => !t ? 'abu' : t.keadaan !== k ? 'hijau' : sisaJalan(t) > 12 ? 'abu' : sisaJalan(t) > 5 ? 'kuning' : 'hijau';
  function langkahGerbang(dt) {
    const gm = gerbang.masuk, gk = gerbang.keluar;
    gm.langkah1(dt); gk.langkah1(dt);
    const tuju = gm.buka() || gk.buka() ? 1 : 0;
    if (tuju !== palang.buka) palang.set(tuju > palang.buka ? Math.min(1, palang.buka + dt / 1.2) : Math.max(0, palang.buka - dt / 1.5));
    // the gate lamp (Abel 2026-12-07): green passed and opening, yellow checking, red empty or HOLD
    const hold = gm.truk && gm.hold >= 0 && gm.langkah === gm.hold;
    palang.lampu(tuju ? 0x22c55e : hold ? 0xe5262b : gm.truk || gk.truk ? 0xf5b400 : 0xe5262b);
    const tm = TRUK.find((t) => LAJUR_MASUK.includes(t.keadaan) || (t.keadaan === TRIP_MASUK && t.s < 12));
    const tk = TRUK.find((t) => (t.keadaan === 'pergi' && sisaJalan(t) < 14) || t.keadaan === 'gerbangKeluar' || (t.keadaan === 'jauh' && t.s < 12));
    const lk = tm?.keadaan === 'gerbangMasuk' ? gm.langkah : tm?.keadaan === TRIP_MASUK ? 99 : -1;
    alat.rfidMasuk.set(bacaRfid(tm, 'datang'));
    alat.kamMasuk.set(lk < 0 ? 'abu' : lk === 0 ? 'kuning' : 'hijau');
    alat.wajah.set(lk < 2 ? 'abu' : lk < 4 ? 'kuning' : 'hijau');
    alat.rfidKeluar.set(bacaRfid(tk, 'pergi'));
    alat.kamKeluar.set(!tk || tk.keadaan === 'pergi' ? 'abu' : tk.keadaan === 'gerbangKeluar' && gk.t < 1.6 ? 'kuning' : 'hijau');
    if (pj) {
      langkahPj(dt);
      alat.cctv.set(gk.langkah !== 'cek' ? 'abu' : pj.tahap === 'lihat' || pj.tahap === 'keTangga' ? 'kuning' : 'hijau');
    }
    // a parked truck (Ujung Berung) waits its turn, then drives to its dock once the yard is free
    for (const t of TRUK) if (t.keadaan === 'antri' && (t.antri -= dt) <= 0 && !halamanSibuk(t)) trip(t, 'dariParkir');
    // a truck away waits a little, then comes along the lane once nobody uses it
    for (const t of TRUK) {
      if (t.keadaan !== 'luar' || (t.jeda -= dt) > 0) continue;
      if (lajurDipakai(t, [...LAJUR_MASUK, ...LAJUR_KELUAR])) continue;
      if (asli) {  // real trucks: only for the next visit of its flow waiting on the road
        const q = antreAsli[flowTruk(t)];
        while (q.length && !KUNJ.has(q[0])) q.shift();
        if (!q.length) continue;
        pakai(t, KUNJ.get(q.shift()));
      }
      trip(t, 'datang');
    }
  }

  // ---------- people ----------
  const kulit = mat(0xa86f4c, {roughness: 0.8}), seragam = mat(0x1e5fcf, {roughness: 0.8}), sarung = mat(0xf2f2f2);
  const HELM = {putih: 0xf5f5f5, kuning: 0xf2c200, merah: 0xd62f2a, oranye: 0xf97316};
  const geoKaki = new THREE.CylinderGeometry(0.075, 0.07, 0.8, 8); geoKaki.translate(0, -0.4, 0);
  const geoLengan = new THREE.CylinderGeometry(0.055, 0.05, 0.6, 8); geoLengan.translate(0, -0.3, 0);
  function orang(x, z, hadap, helm = 'putih', palu = false) {
    const g = new THREE.Group(); g.position.set(x, 0, z); g.rotation.y = hadap;
    const k = [-0.1, 0.1].map((o) => { const m = new THREE.Mesh(geoKaki, seragam); m.position.set(o, 0.82, 0); g.add(m); return m; });
    const badan = new THREE.Mesh(new THREE.CylinderGeometry(0.19, 0.17, 0.62, 10), seragam); badan.position.y = 1.13; g.add(badan);
    const lengan = [-0.24, 0.24].map((o) => { const p = new THREE.Group(); p.position.set(o, 1.38, 0); const m = new THREE.Mesh(geoLengan, seragam); p.add(m);
      const t = new THREE.Mesh(new THREE.SphereGeometry(0.06, 8, 6), sarung); t.position.y = -0.62; p.add(t); g.add(p); return p; });
    const kepala = new THREE.Mesh(new THREE.SphereGeometry(0.12, 12, 10), kulit); kepala.position.y = 1.58; g.add(kepala);
    const h = new THREE.Mesh(new THREE.SphereGeometry(0.145, 14, 8, 0, Math.PI * 2, 0, Math.PI / 2), mat(HELM[helm], {roughness: 0.35})); h.position.y = 1.62; g.add(h);
    const tepi = new THREE.Mesh(new THREE.CylinderGeometry(0.19, 0.19, 0.015, 16), mat(HELM[helm], {roughness: 0.35})); tepi.position.y = 1.62; g.add(tepi);
    if (palu) {
      const p = new THREE.Group(); p.position.y = -0.62; lengan[1].add(p);
      const gagang = new THREE.Mesh(new THREE.CylinderGeometry(0.015, 0.015, 0.3, 6), mat(0x8a5a2b)); gagang.rotation.x = Math.PI / 2; gagang.position.z = 0.13; p.add(gagang);
      const kp = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 0.12, 10), mat(0x202226)); kp.position.z = 0.28; p.add(kp);
    }
    g.traverse((m) => { m.castShadow = true; });
    scene.add(g);
    return {g, k, lengan, fase: Math.random() * 6};
  }
  const op = {
    bongkar: [orang(-6.6, -13.1, 0, 'putih'), orang(-5.4, -13.5, 0, 'kuning')],
    muat: [orang(5.4, -13.1, Math.PI, 'merah'), orang(6.6, -13.5, Math.PI, 'putih')],
    // six, two fillers each, standing between the chain and their fillers
    isi: KELOMPOK_ISI.map((fs, j) => orang(fs.reduce((x, i) => x + PENGISI[i].x, 0) / fs.length, 6.15, 0, j % 2 ? 'merah' : 'putih')),
    // two put the seal caps on, the last one taps them down (Abel 2026-11-30)
    segel: [-1.5, -2.3, -3.1].map((z, j) => orang(12.75, z, -Math.PI / 2, ['putih', 'kuning', 'putih'][j], j === 2)),
    // one operator per Timbang Kosong line, on the reject table's side (Abel 2026-11-30)
    kosong: MASUK.map((m) => orang(m.x + (m.x < -6 ? -1.9 : 1.9), Z_SKALA - 0.7, m.x < -6 ? Math.PI / 2 : -Math.PI / 2, 'putih')),
  };
  // one operator per Timbang Isi line too: it carries its line's underfilled cylinders back onto the loop beside it, from
  // where they go round to filling
  const pembawa = KELUAR.map((k) => {
    const x = k.x + (k.x > 6 ? 2.4 : -2.4), rumah = new THREE.Vector3(x, 0, Z_SKALA - 0.7);
    const b = {k, o: orang(x, rumah.z, k.x > 6 ? -Math.PI / 2 : Math.PI / 2, 'kuning'), rumah, hadap: k.x > 6 ? -Math.PI / 2 : Math.PI / 2,
      sKembali: LOOP.dekat(x, -5), tugas: null, tahap: '', jalan: false};
    b.taruh = () => { const t = titikLoop(b.sKembali); t.z -= 0.55; t.y = 0; return t; };
    b.lepas = (e) => {
      if (!bebas(b.sKembali)) return false;
      pindah(e, LOOP, b.sKembali); e.mode = 'jalan'; e.keadaan = 'kurang'; e.segel = 0; e.pembawa = null; return true;  // its seal comes off for the refill
    };
    return b;
  });
  // a Timbang Kosong line's operator takes a rejected empty off the reject table's end and carries it back onto the
  // unload truck (Abel 2026-11-30: it moves to fetch it)
  // the gate keeper in the post with the Face ID tablet, and a truck's driver at the post's window while it is checked in
  if (!ujb) orang(POS_X - 0.4, POS_Z, -Math.PI / 2, 'putih');  // facing the west wall's window and the tablet
  if (ujb) {  // Ujung Berung's security guard in front of the post, facing the lane
    orang(UJB.pos[0] + 0.8, UJB.pos[1] - 2.1, Math.PI, 'putih');
    // a sprite always faces the camera and ignores the mirror, so its text must not be flipped back
    scene.traverse((o) => { if (o.isSprite && o.material.map) { o.material.map.repeat.x = 1; o.material.map.offset.x = 0; } });
  }
  const sopir = orang(PINTU_X, GERBANG.jalur + 1.6, 0, 'kuning'); sopir.g.visible = false;
  // Ujung Berung's gate keeper (Abel 2026-12-20): orange helmet and vest, not the driver. Waits at the office; a truck
  // coming in: walks to the tablet on the RFID pole and meets its driver there (Face ID, APD), then back. A truck going
  // out: up the tangga pengawas to look into the truck stopped in the gate (with the tangga's CCTV), down, to the cab's
  // near (south) side with the papers, out of the lane, and the truck goes
  const pj = ujb ? {o: orang(UJB.kantor[0], UJB.kantor[1] - 3.3, Math.PI, 'oranye'), rute: [], tahap: 'rumah', tunggu: 0, jalan: false} : null;
  const PJ = ujb && (() => {
    const [tx, tz] = UJB.tangga, J = GERBANG.jalur;
    // round the tangga (its stairs, legs) by its east and west sides
    return {rumah: [UJB.kantor[0], UJB.kantor[1] - 3.3], temu: [TIANG[0] - 0.9, TIANG[1] - 0.2],
      timur: [tx + 2.7, tz + 3.7],
      bawah: [tx + 1, tz + 3.7], atas: [tx + 1, tz + 0.6, 2.66], lihat: [tx + 0.4, tz - 0.4, 2.66],
      luar: [tx + 2.5, GERBANG.z1 + 0.8], pintu: [GERBANG.x - 4.2, J + 2.1]};  // the cab's south side, toward the tangga
  })();
  if (pj) {
    // the orange vest and its two reflective stripes
    for (const [y, r0, r1, h, m] of [[1.15, 0.205, 0.185, 0.5, mat(0xf97316, {roughness: 0.7})], [1.05, 0.21, 0.19, 0.04, mat(0xe8eef5)], [1.25, 0.21, 0.19, 0.04, mat(0xe8eef5)]]) {
      const v = new THREE.Mesh(new THREE.CylinderGeometry(r0, r1, h, 10), m); v.position.y = y; v.castShadow = true; pj.o.g.add(v);
    }
    pj.kertas = new THREE.Mesh(new THREE.BoxGeometry(0.22, 0.01, 0.3), mat(0xffffff)); pj.kertas.position.set(0, -0.62, 0.12); pj.kertas.visible = false; pj.o.lengan[1].add(pj.kertas);
  }
  function majuPj(dt) {  // along its waypoints [x, z, y], up and down the stairs too; true when it stands at the last one
    const w = pj.rute[0]; if (!w) return true;
    const p = pj.o.g.position, dx = w[0] - p.x, dy = (w[2] ?? 0) - p.y, dz = w[1] - p.z, l = Math.hypot(dx, dy, dz);
    if (Math.hypot(dx, dz) > 0.05) { const a = Math.atan2(dx, dz), sel = Math.atan2(Math.sin(a - pj.o.g.rotation.y), Math.cos(a - pj.o.g.rotation.y)); pj.o.g.rotation.y += Math.sign(sel) * Math.min(Math.abs(sel), 8 * dt); }
    if (l > 0.03) { const k = Math.min(1, (1.4 * dt) / l); p.x += dx * k; p.y += dy * k; p.z += dz * k; pj.jalan = true; return false; }
    pj.rute.shift(); return !pj.rute.length;
  }
  function langkahPj(dt) {
    pj.jalan = false;
    if (!majuPj(dt)) return;
    const gm = gerbang.masuk, gk = gerbang.keluar, ke = (...r) => { pj.rute = r; };
    switch (pj.tahap) {
      case 'rumah':
        if (gk.truk) { ke(PJ.bawah, PJ.atas, PJ.lihat); pj.tahap = 'keTangga'; }
        else if (gm.truk || TRUK.some((t) => t.keadaan === 'datang')) { ke(PJ.timur, PJ.temu); pj.tahap = 'keTemu'; }
        break;
      case 'keTemu': pj.tahap = 'temu'; pj.o.g.rotation.y = 2; break;  // toward the driver at the tablet
      case 'temu': if (gm.truk ? gm.langkah >= 4 : !TRUK.some((t) => t.keadaan === 'datang')) { ke(PJ.timur, PJ.rumah); pj.tahap = 'pulang'; } break;
      case 'pulang': pj.tahap = 'rumah'; pj.o.g.rotation.y = Math.PI; break;
      case 'keTangga': pj.tahap = 'lihat'; pj.tunggu = 0; pj.o.g.rotation.y = 2.4; break;  // into the truck's bed
      case 'lihat':
        if (!gk.truk) { ke(PJ.atas, PJ.bawah, PJ.rumah); pj.tahap = 'pulang'; break; }
        if (gk.langkah === 'cek' && (pj.tunggu += dt) >= 3) { ke(PJ.atas, PJ.bawah, PJ.timur, PJ.luar, PJ.pintu); pj.tahap = 'keSopir'; }
        break;
      case 'keSopir': pj.tahap = 'serah'; pj.tunggu = 0; pj.kertas.visible = true; pj.o.g.rotation.y = Math.PI; break;
      case 'serah': if ((pj.tunggu += dt) >= 1.8) { pj.kertas.visible = false; ke(PJ.luar); pj.tahap = 'keluarLajur'; } break;
      case 'keluarLajur': if (gk.truk) gk.lepas(); ke(PJ.timur, PJ.rumah); pj.tahap = 'pulang'; break;
    }
  }
  // the driver's walk (Abel 2026-12-08): from the cab's door on the south side straight to the tablet on the post's west
  // wall, east of the RFID pole and west of the plate camera, so it passes no device
  const SOPIR_PINTU = [PINTU_X, GERBANG.jalur + 1.6], SOPIR_TABLET = ujb ? [TIANG[0], TIANG[1] - 0.6] : [POS_X - 2.4 / 2 - 0.45, POS_Z];
  const SOPIR_ARAH = Math.atan2(SOPIR_TABLET[0] - SOPIR_PINTU[0], SOPIR_TABLET[1] - SOPIR_PINTU[1]);
  // a fill operator's two fillers; it carries every cylinder between the chain and its scales by hand
  const pengisi = op.isi.map((o, j) => ({o, fs: KELOMPOK_ISI[j].map((i) => PENGISI[i]), tugas: null, tahap: '', jalan: false}));
  for (const p of pengisi) for (const f of p.fs) f.op = p;
  const pengambil = MASUK.map((m, i) => {
    const o = op.kosong[i], ke = m.x < -6 ? -1 : 1;
    return {k: m, o, rumah: o.g.position.clone(), hadap: o.g.rotation.y, tugas: null, tahap: '', jalan: false,
      taruh: () => new THREE.Vector3(m.x + ke * 0.9, 0, -12.7),
      lepas: (e) => { hapus(e); if (trukBongkar.keadaan === 'parkir') muatan = Math.min(1, muatan + 1 / KAP); return true; }};
  });

  // ---------- simulation ----------
  const acak = rng(seed);
  const normal = (m, sd) => m + sd * Math.sqrt(-2 * Math.log(acak() || 1e-9)) * Math.cos(2 * Math.PI * acak());
  const MAKS = 420;
  const [mBadan, mKerah] = kelompok(MAKS);
  const mSegel = new THREE.InstancedMesh(geoSegel, kuning, MAKS); mSegel.count = 0; mSegel.frustumCulled = false; scene.add(mSegel);
  const mKetok = new THREE.InstancedMesh(geoKetok, kuningKetok, MAKS); mKetok.count = 0; mKetok.frustumCulled = false; scene.add(mKetok);
  const tabung = [];
  const stat = {tungguMaks: 0, tungguLama: 0, putarIsi: 0, kosongLewat: 0, masuk: 0, tolakKosong: 0, kurang: 0, dimuat: 0, segel: 0, timbangIsi: 0, sumKosong: 0, nKosong: 0, sumIsi: 0, nIsi: 0, t: 0,
    masukGate: 0, keluarGate: 0, hold: 0};
  const bacaan = Object.fromEntries([...MASUK.map((_, i) => ['k' + i, null]), ...KELUAR.map((_, i) => ['i' + i, null])]);
  let muatan = 0.92, isiTruk = 0.05, isiSkid = false;
  const mulaiJam = Date.now() - 240 * 1000;  // the gate's clock reads now once the warm start below has run
  for (const t of TRUK) { identitas(t); logbook.push({plat: t.plat, masuk: jam(), keluar: null}); }
  const KAP = 224;  // cylinders per truck (the bed grid)

  const bebas = (s0, jarak = GAP) => LOOP.isi.every((e) => { const d = Math.abs(e.s - s0) % LOOP.len; return Math.min(d, LOOP.len - d) >= jarak; });
  const awalBebas = (j) => j.isi.every((e) => e.s >= GAP);
  function pindah(e, j, s = 0) { if (e.j) e.j.isi.splice(e.j.isi.indexOf(e), 1); e.j = j; e.s = s; if (j) j.isi.push(e); }
  const titikLoop = (s) => { const p = LOOP.at(s); return new THREE.Vector3(p.x, BELT_Y, p.z); };

  function lahir(m) {
    const ringan = acak() < 0.04;
    const e = {mode: 'jalan', keadaan: 'kosong', segel: 0, tara: ringan ? 4.8 + acak() * 0.14 : Math.max(4.95, normal(5.02, 0.035)), bruto: 0, pos: new THREE.Vector3(), tunggu: 0, m};
    e.bruto = e.tara; e.stop = m.sSkala; e.henti = (ee) => timbangKosong(ee, m);
    pindah(e, m.jalur, 0); tabung.push(e); muatan -= 1 / KAP;
  }
  function timbangKosong(e, m) {
    stat.masuk++; bacaan['k' + MASUK.indexOf(m)] = {v: e.tara, ok: e.tara >= MIN_KOSONG};
    m.tb.l.set(kg(e.tara), '#fff', e.tara >= MIN_KOSONG ? 'LOLOS' : 'PISAH'); m.tb.lampu(e.tara >= MIN_KOSONG ? 0x22c55e : 0xe5262b); m.lampuT = 1.4;
    if (e.tara < MIN_KOSONG) { stat.tolakKosong++; e.alih = m.tolak; }
    else { stat.sumKosong += e.tara; stat.nKosong++; }
    e.stop = null;
  }
  function timbangIsi(e, k) {
    const ok = e.bruto >= MIN_ISI;
    stat.timbangIsi++; bacaan['i' + KELUAR.indexOf(k)] = {v: e.bruto, ok};
    k.tb.l.set(kg(e.bruto), '#fff', ok ? 'LOLOS' : 'KURANG'); k.tb.lampu(ok ? 0x22c55e : 0xe5262b); k.lampuT = 1.4;
    if (!ok) { stat.kurang++; e.alih = k.tolak; } else { stat.sumIsi += e.bruto; stat.nIsi++; }
    e.stop = null;
  }
  function hapus(e) { pindah(e, null); tabung.splice(tabung.indexOf(e), 1); }

  function langkahJalur(j, dt, v, diUjung) {
    j.isi.sort((a, b) => b.s - a.s);
    for (let i = 0; i < j.isi.length; i++) {
      const e = j.isi[i];
      if (e.tunggu > 0) { e.tunggu -= dt; continue; }
      if (e.alih) {  // leave sideways onto the reject table once its start is free
        if (awalBebas(e.alih)) { const a = e.alih; e.alih = null; pindah(e, a, 0); i--; }
        continue;
      }
      const depan = i ? j.isi[i - 1].s - GAP : j.len;
      let s = Math.min(e.s + v * dt, depan, j.len);
      if (e.stop != null && e.s < e.stop && s >= e.stop) { s = e.stop; e.s = s; e.tunggu = 1.1; const h = e.henti; e.henti = null; setTimeout0(() => h?.(e)); continue; }
      e.s = Math.max(e.s, s);
      if (e.s >= j.len - 1e-6 && i === 0) { if (diUjung(e)) i--; }
    }
  }
  // station handlers run after the line's loop (they may move the cylinder to another line)
  const antre = [];
  const setTimeout0 = (f) => antre.push(f);

  function langkahLoop(dt) {
    const L = LOOP.len, isi = LOOP.isi;
    isi.sort((a, b) => a.s - b.s);
    const n = isi.length, maju = [];
    for (let i = 0; i < n; i++) {
      const e = isi[i], d = n > 1 ? ((isi[(i + 1) % n].s - e.s + L) % L) - GAP : Infinity;
      maju.push(e.tahan && e.tahanT <= 6 ? 0 : Math.max(0, Math.min(V_LOOP * dt, d)));
    }
    for (let i = 0; i < n; i++) {
      const e = isi[i], s0 = e.s, s1 = s0 + maju[i];
      e.s = s1 % L;
      const lewat = (x) => (s0 < x && s1 >= x) || (s0 < x + L && s1 >= x + L);
      // an empty (or underfilled) cylinder nobody took stops in front of the last filler and the chain queues behind it, as an
      // accumulating chain does: an empty that went round past the leak test and the seal crew looked like a missed seal
      // (Abel 2026-11-30)
      if (e.keadaan !== 'isi' && !e.lepas && lewat(S_TAHAN)) { e.s = S_TAHAN; e.tahan = true; e.tahanT = 0; continue; }
      // shortcut: a held empty nobody took in 6 s goes on round (counted in kosongLewat), else the queue behind it could lock
      // the floor; the admission below keeps it rare
      if (e.tahan && (e.tahanT += dt) > 6) { e.tahan = false; e.lepas = true; }
      if (e.keadaan !== 'isi' && lewat(S_BAK[0])) { stat.kosongLewat++; e.lepas = false; }
      if (e.keadaan === 'isi' && !e.segel && lewat(S_PASANG)) e.segel = 1;
      if (e.keadaan === 'isi' && e.segel === 1 && lewat(S_KETOK)) { e.segel = 2; stat.segel++; }
      if (e.keadaan === 'isi' && e.segel === 2) {
        const k = KELUAR.find((kk) => lewat(kk.sLoop) && awalBebas(kk.jalur));
        if (k) antre.push(() => { if (e.j === LOOP && awalBebas(k.jalur)) { pindah(e, k.jalur, 0); e.stop = k.sSkala; e.henti = (ee) => timbangIsi(ee, k); } });
      }
    }
  }
  const selesai = (f) => f.tabung?.mode === 'isi' && f.tabung.t >= f.tabung.dur;
  // the empties on the chain in front of the fillers, with their x (only the south side, between the first and last filler)
  const kosongDepan = () => LOOP.isi.filter((e) => e.keadaan !== 'isi').map((e) => ({e, p: LOOP.at(e.s)})).filter(({p}) => p.z > 4.9 && p.x > PENGISI[0].x - 0.8 && p.x < PENGISI[11].x + 0.8);
  function mulaiIsi(e, f) {
    f.tabung = e; e.tahan = false; e.mode = 'isi'; e.t = 0; e.pos.set(f.x, 0.65, f.z);
    // the filling scale is set to a gross weight, never under 8,01 kg (else a light tare would always fail Timbang Isi);
    // about 1 in 20 comes out short, the case Timbang Isi catches
    const tuju = Math.max(e.tara + 3.01, 8.01);
    e.target = e.keadaan === 'kurang' ? tuju + acak() * 0.03 : acak() < 0.05 ? tuju - 0.04 - acak() * 0.1 : tuju + Math.abs(normal(0, 0.012));
    e.awal = e.bruto; e.dur = 6 + acak() * 2;  // an operator's fill (Abel 2026-11-30: 13-17 s, then 9-12, then faster still)
  }

  // walk a worker to a spot: turn toward it first, walk forward (legs moving), then turn to face `hadap` (null: keep);
  // true once there and facing it. Sliding sideways with the legs walking forward looked wrong (Abel 2026-11-30)
  function jalanKe(b, tuju, hadap, dt, v = 1.2) {
    const pos = b.o.g.position, d = tuju.clone().sub(pos); d.y = 0;
    // the last 0,3 m is a short step without turning: turning toward a target a few centimetres away spun the body round
    // and back (the glitch, Abel 2026-11-30)
    const l = d.length(), arah = l < 0.3 ? hadap : Math.atan2(d.x, d.z);
    if (arah != null) {
      const sel = Math.atan2(Math.sin(arah - b.o.g.rotation.y), Math.cos(arah - b.o.g.rotation.y)), putar = 7 * dt;
      const dr = Math.abs(sel) <= putar ? sel : Math.sign(sel) * putar;
      b.o.g.rotation.y += dr; if (b.fs) stat.putarIsi += Math.abs(dr);  // the soak's glitch check
      if (Math.abs(sel) > 0.35) return false;  // still turning
    }
    if (l < 0.05) return true;
    pos.addScaledVector(d, Math.min(1, (v * dt) / l)); b.jalan = true;
    return false;
  }
  function langkah(dt) {
    stat.t += dt;
    // the trucks: an empty unload truck and a full load truck drive off, the next one comes and backs in
    // with real trucks a truck leaves when its visit closes, whatever it carries
    if (trukBongkar.keadaan === 'parkir' && (asli ? kunjSelesai(trukBongkar) : muatan <= 0.004) && !halamanSibuk(trukBongkar) && !lajurDipakai(trukBongkar, LAJUR_MASUK)) trip(trukBongkar, 'pergi');
    if (trukMuat.keadaan === 'parkir' && (asli ? kunjSelesai(trukMuat) : isiTruk >= 1) && !halamanSibuk(trukMuat) && !lajurDipakai(trukMuat, LAJUR_MASUK)) trip(trukMuat, 'pergi');
    jalankan(trukBongkar, dt); jalankan(trukMuat, dt);
    langkahGerbang(dt);
    // the storage tank: a skid tank tops it up when it runs low (simulated, not drawn)
    if (isiTangki < 6000) isiSkid = true;
    if (isiSkid && (isiTangki += 60 * dt) >= 20000) isiSkid = false;
    // unload: two lines fed from the parked truck while it has cargo
    for (const m of MASUK) {
      m.jeda = (m.jeda || acak() * 2) - dt;
      if (m.jeda <= 0 && trukBongkar.keadaan === 'parkir' && muatan > 0.004 && awalBebas(m.jalur)) { lahir(m); m.jeda = 1.1 + acak() * 0.6; }  // more than the fillers take: the loop runs full, as in the film
      if ((m.lampuT -= dt) <= 0 && m.lampuT > -1) { m.tb.lampu(null); }
    }
    for (const k of KELUAR) if ((k.lampuT -= dt) <= 0 && k.lampuT > -1) k.tb.lampu(null);

    // admit empties only while the loop has room, so filled cylinders always find their way out to the load lines
    const penuh = LOOP.isi.length >= 0.62 * (LOOP.len / GAP);
    for (const m of MASUK) {
      langkahJalur(m.jalur, dt, V_LINE, (e) => {
        // about three empties per filler on the chain at most: more only queue in front of the last filler
        if (penuh || !bebas(m.sLoop) || LOOP.isi.filter((x) => x.keadaan !== 'isi').length >= 3 * PENGISI.length) return false;
        pindah(e, LOOP, m.sLoop); return true;
      });
      langkahJalur(m.tolak, dt, V_LINE, (e) => { const b = pengambil[MASUK.indexOf(m)]; if (!b.tugas) { b.tugas = e; b.tahap = 'ambil'; } return false; });
    }
    langkahLoop(dt);
    for (const [i, k] of KELUAR.entries()) {
      // loaded only onto a parked truck that has room; meanwhile the line waits
      langkahJalur(k.jalur, dt, V_LINE, (e) => { if (trukMuat.keadaan !== 'parkir' || isiTruk >= 1) return false; hapus(e); stat.dimuat++; isiTruk = Math.min(1, isiTruk + 1 / KAP); return true; });
      langkahJalur(k.tolak, dt, V_LINE, (e) => { const b = pembawa[i]; if (!b.tugas) { b.tugas = e; b.tahap = 'ambil'; } return false; });
    }
    antre.splice(0).forEach((f) => f());

    // filling
    for (const f of PENGISI) {
      const e = f.tabung;
      if (!e) continue;
      if (e.mode === 'isi') {
        e.t += dt;
        const p = Math.min(1, e.t / e.dur);
        const b = e.awal + (e.target - e.awal) * p;
        isiTangki -= b - e.bruto;  // the gas comes out of the storage tank
        e.bruto = b;
        f.l.set(kg(e.bruto), p < 1 ? '#fff' : '#b8f5c8');
      }
    }
    // the fill operators (Abel 2026-11-30): a full cylinder off its scale back onto the chain first, else, at a free scale,
    // the nearest empty passing within reach onto it. Each stays in front of its own two fillers (`zona`) and never chases a
    // cylinder further away; each walk turns the body first, then walks forward
    const depan = kosongDepan();
    for (const p of pengisi) {
      p.jalan = false;
      if (p.tahap !== p.tahapLalu) { p.tahapLalu = p.tahap; p.sejak = 0; }
      p.sejak = (p.sejak || 0) + dt;
      if (p.tahap === 'taruh' || p.tahap === 'tunggu') { stat.tungguMaks = Math.max(stat.tungguMaks, p.sejak); if (p.sejak > 8 && !p.lama) { p.lama = true; stat.tungguLama++; } } else p.lama = false;
      const x = p.o.g.position.x, zona = [p.fs[0].x - 0.75, p.fs[1].x + 0.75];
      const diZona = (q) => q.x >= zona[0] && q.x <= zona[1];
      const terdekat = (jangkau) => depan.filter(({e, p: q}) => e.j === LOOP && diZona(q) && Math.abs(q.x - x) <= jangkau).sort((a, b) => Math.abs(a.p.x - x) - Math.abs(b.p.x - x))[0];
      if (!p.tugas) {
        const f = p.fs.find((ff) => selesai(ff)), g = p.fs.find((ff) => !ff.tabung);
        if (f) p.tugas = {jenis: 'angkat', f}, p.tahap = 'keTimbang';
        else if (g) p.tugas = {jenis: 'isi', f: g}, p.tahap = 'tunggu';
      }
      if (!p.tugas) continue;
      const {jenis, f} = p.tugas, diTimbang = new THREE.Vector3(f.x, 0, 6.7), diKonveyor = new THREE.Vector3(f.x, 0, 5.6);
      const ambil = (e) => { pindah(e, null); e.tahan = false; e.mode = 'dibawa'; e.pembawa = p; p.bawa = e; };
      if (p.tahap === 'keTimbang' && jenis === 'angkat') {
        if (jalanKe(p, diTimbang, 0, dt)) { const e = f.tabung; f.tabung = null; f.l.set('0,00 kg'); e.keadaan = 'isi'; e.mode = 'dibawa'; e.pembawa = p; p.bawa = e; p.tahap = 'taruh'; }
      } else if (p.tahap === 'taruh' || p.tahap === 'tunggu') {
        // it waits at a fixed spot on the chain in front of its filler (never a moving target: chasing gaps and cylinders
        // turned the body back and forth, the glitch, Abel 2026-11-30) and acts on the nearest empty within reach: carrying a
        // full one it swaps them (its scale is free now) or sets the full one into the gap in front of it; at a free scale it
        // takes the empty
        if (p.tahap === 'tunggu' && p.fs.some((ff) => ff !== f && selesai(ff))) { p.tugas = null; continue; }
        // an empty held at the end of filling on its own stretch stands still, so it fetches that one (no moving target)
        const ditahan = depan.find(({e, p: q}) => e.tahan && diZona(q));
        if (jalanKe(p, ditahan ? new THREE.Vector3(ditahan.p.x, 0, 5.6) : diKonveyor, Math.PI, dt)) {
          const k = terdekat(0.45), penuh = p.bawa, sDepan = S_SELATAN + x + 10;
          if (k && penuh) { const sT = k.e.s; ambil(k.e); pindah(penuh, LOOP, sT); penuh.mode = 'jalan'; penuh.pembawa = null; p.tugas = {jenis: 'isi', f}; p.tahap = 'keTimbang'; }
          else if (k) { ambil(k.e); p.tahap = 'keTimbang'; }
          else if (penuh && bebas(sDepan, 0.3)) { p.bawa = null; penuh.pembawa = null; pindah(penuh, LOOP, sDepan); penuh.mode = 'jalan'; p.tugas = null; }
        }
      } else if (p.tahap === 'keTimbang' && jalanKe(p, diTimbang, 0, dt)) { const e = p.bawa; p.bawa = null; e.pembawa = null; mulaiIsi(e, f); p.tugas = null; }
    }
    // each scale line's operator: walk to the reject table's end, carry the cylinder where it goes (Timbang Isi: onto the
    // loop beside the line, then round to filling as `kurang`; Timbang Kosong: back onto the truck), walk back
    for (const b of [...pembawa, ...pengambil]) {
      b.jalan = false;
      if (b.tugas) {
        const e = b.tugas;
        if (b.tahap === 'ambil') { const p = e.j ? e.j.at(e.s) : e.pos; if (jalanKe(b, new THREE.Vector3(p.x, 0, p.z - 0.45), null, dt)) { pindah(e, null); e.mode = 'dibawa'; e.pembawa = b; b.tahap = 'bawa'; } }
        else if (b.tahap === 'bawa' && jalanKe(b, b.taruh(), null, dt) && b.lepas(e)) { b.tugas = null; b.tahap = 'pulang'; }
      } else if (b.tahap === 'pulang' && jalanKe(b, b.rumah, b.hadap, dt)) b.tahap = '';
    }
  }

  // ---------- drawing ----------
  const V = new THREE.Vector3();
  let dtGambar = 0;
  function gambarTabung(waktu, dt) {
    dtGambar = dt;
    let n = 0;
    for (const e of tabung) {
      if (e.mode === 'jalan' && e.j) {
        const p = e.j.at(e.s);
        e.pos.set(p.x, BELT_Y - (e.j === LOOP ? celup(e.s) : 0), p.z);
      } else if (e.mode === 'dibawa') {
        const o = e.pembawa.o.g; V.set(0, 0.95, 0.42).applyAxisAngle(THREE.Object3D.DEFAULT_UP, o.rotation.y).add(o.position); e.pos.copy(V); e.pos.y = 0.72;
      }
      if (n >= MAKS) break;
      M4.makeTranslation(e.pos.x, e.pos.y, e.pos.z);
      mBadan.setMatrixAt(n, M4); mKerah.setMatrixAt(n, M4); mSegel.setMatrixAt(n, e.segel === 1 ? M4 : NOL); mKetok.setMatrixAt(n, e.segel === 2 ? M4 : NOL); n++;
    }
    for (const m of [mBadan, mKerah, mSegel, mKetok]) { m.count = n; m.instanceMatrix.needsUpdate = true; }
    trukBongkar.tampil(Math.max(0, muatan)); trukMuat.tampil(isiTruk);
    // people: a small motion per job
    const t = waktu;
    for (const o of op.bongkar) { const a = Math.sin(t * 2.4 + o.fase); o.lengan.forEach((l) => (l.rotation.x = -0.9 - 0.5 * a)); }
    for (const o of op.muat) { const a = Math.sin(t * 2.4 + o.fase); o.lengan.forEach((l) => (l.rotation.x = -0.9 - 0.5 * a)); }
    const langkahKaki = (o, jalan, cepat = 6) => { const a = jalan ? Math.sin(t * cepat + o.fase) * 0.45 : 0; o.k[0].rotation.x = a; o.k[1].rotation.x = -a; };
    for (const p of pengisi) {
      langkahKaki(p.o, p.jalan, 8);
      // carrying: both arms forward; at the scale: hands on the valve
      p.o.lengan.forEach((l, i) => (l.rotation.x = p.bawa ? -1.1 : p.jalan ? -0.2 + 0.25 * Math.sin(t * 8 + i * Math.PI) : -1.0 + 0.06 * Math.sin(t * 0.8 + i + p.o.fase)));
    }
    // the seal crew works only on a filled cylinder in front of it, else its arms rest (Abel 2026-11-30)
    for (const [j, o] of op.segel.entries()) {
      const p = o.g.position, ada = LOOP.isi.some((e) => e.keadaan === 'isi' && Math.hypot(e.pos.x - (p.x - 0.75), e.pos.z - p.z) < 0.45);
      const tuju = !ada ? [-0.15, -0.15] : j === 2 ? [-1.2, -1.6 - 0.9 * Math.max(0, Math.sin(t * 9 + o.fase))]
        : [0, 1].map((i) => -1.25 - 0.25 * Math.max(0, Math.sin(t * 4 + o.fase + i * Math.PI)));
      o.lengan.forEach((l, i) => (l.rotation.x += (tuju[i] - l.rotation.x) * Math.min(1, dt * 12)));
    }
    for (const b of [...pembawa, ...pengambil]) { langkahKaki(b.o, b.jalan, 8); b.o.lengan.forEach((l) => (l.rotation.x = b.tugas && b.tahap === 'bawa' ? -1.1 : -0.2)); }
    // the pushers: the plate follows a rejected cylinder off the line for its first 0,5 m, then goes home
    for (const m of [...MASUK, ...KELUAR]) {
      const e = m.tolak.isi.find((x) => x.s < 0.55 && x.mode === 'jalan'), tuju = e ? e.s + 0.24 : 0;
      m.tb.ext = tuju > m.tb.ext ? tuju : Math.max(0, m.tb.ext - 1.2 * dt);
      m.tb.dorong(m.tb.ext);
    }
    air.material.opacity = 0.5 + 0.06 * Math.sin(t * 3);
    const gm = gerbang.masuk;
    // the driver (Abel 2026-12-07): steps down from the cab, walks to the post's window, stays for Face ID and APD, walks
    // back and climbs in. The first and last quarter of a walking step is the climb
    const st = gm.truk ? gm.langkah : -1, f = st >= 0 && st < LANGKAH_MASUK.length ? Math.min(1, gm.t / LANGKAH_MASUK[st][1]) : 0;
    sopir.g.visible = st >= 1 && st <= 4;
    if (sopir.g.visible) {
      const naik = st === 1 ? Math.max(0, 1 - f / 0.25) : st === 4 ? Math.max(0, (f - 0.75) / 0.25) : 0;
      const w = st === 1 ? Math.max(0, (f - 0.25) / 0.75) : st === 4 ? Math.max(0, 1 - f / 0.75) : 1;
      const [xa, za] = SOPIR_PINTU, [xb, zb] = SOPIR_TABLET;
      sopir.g.position.set(xa + (xb - xa) * w, 0.9 * naik, za + (zb - za) * w - 0.5 * naik);
      sopir.g.rotation.y = st === 1 ? (f < 0.25 ? 0 : SOPIR_ARAH) : st === 4 ? (f > 0.75 ? Math.PI : SOPIR_ARAH + Math.PI) : Math.PI / 2;
      langkahKaki(sopir, (st === 1 || st === 4) && naik === 0 && w > 0 && w < 1, 9);
    }
    if (pj) langkahKaki(pj.o, pj.jalan, 9);
  }

  // station labels (HTML, projected) and the station card
  const label = STASIUN.map((st) => {
    const d = document.createElement('div'), b = document.createElement('span'), n = document.createElement('span'), t = document.createElement('span');
    d.className = 'lbl' + (st.gate ? ' gate' : st.auto ? ' auto' : '');
    b.className = 'b'; n.className = 'n'; t.className = 't';
    n.textContent = st.no;
    t.textContent = st.n;
    if (st.sub) { const s = document.createElement('small'); s.textContent = st.sub; t.append(s); }
    b.append(n, t); d.append(b);
    b.addEventListener('click', () => pilih(st));
    root.append(d);
    return {st, d, v: new THREE.Vector3(...st.p)};
  });
  // the station list (Abel 2026-11-30): every station with a live figure; a click flies there like its label
  const daftar = $('.daftar'), barisSt = {};
  for (const st of STASIUN) {
    const b = document.createElement('button'), i = document.createElement('i'), tx = document.createElement('span'), nl = document.createElement('span');
    if (st.gate || st.auto) i.className = st.gate ? 'gate' : 'auto';
    i.textContent = st.no;   // the pin's number
    i.setAttribute('aria-hidden', 'true');
    tx.className = 'tx'; const bb = document.createElement('b'); bb.textContent = st.n; const sm = document.createElement('small'); sm.textContent = st.ket || (st.gate ? 'Gate SPBE' : st.auto ? 'Otomatis · usulan' : 'Operator');
    tx.append(bb, sm); nl.className = 'nl';
    b.append(i, tx, nl); b.addEventListener('click', () => pilih(st)); daftar.append(b);
    barisSt[st.k] = {b, nl};
  }
  const nilaiSt = () => ({
    gerbang: gerbang.masuk.truk ? 'Masuk · ' + statusMasuk()[0] : gerbang.keluar.truk ? 'Keluar' : 'Kosong',
    pos: gerbang.masuk.truk && gerbang.masuk.langkah >= 1 ? gerbang.masuk.truk.sopir : 'Siaga',
    tangki: `${angka(isiTangki)} kg`,
    bongkar: trukBongkar.keadaan === 'parkir' ? `Truk ${Math.round(Math.max(0, muatan) * 100)}%` : 'Ganti truk',
    kosong: `${angka(stat.masuk)} ditimbang`,
    isi: `${PENGISI.filter((f) => f.tabung).length}/12 mengisi`,
    bocor: `${LOOP.isi.filter((e) => celup(e.s) > 0).length} di baskom`,
    segel: `${angka(stat.segel)} disegel`,
    penuh: `${angka(stat.timbangIsi)} ditimbang`,
    muat: trukMuat.keadaan === 'parkir' ? `Truk ${Math.round(isiTruk * 100)}%` : 'Truk berangkat',
  });
  const info = $('.info');
  $('.info button').addEventListener('click', () => { info.classList.remove('buka'); for (const r of Object.values(barisSt)) r.b.classList.remove('aktif'); for (const l of label) l.d.classList.remove('on'); });
  let terbangKam = null;
  function pilih(st) {
    for (const [k, r] of Object.entries(barisSt)) r.b.classList.toggle('aktif', k === st.k);
    for (const l of label) l.d.classList.toggle('on', l.st === st);   // the chosen pin keeps its name showing
    info.querySelector('h3').textContent = st.n + (st.sub ? ` · ${st.sub}` : '');
    info.querySelector('.mode').textContent = st.ket?.toUpperCase() || (st.gate ? 'GATE SPBE' : st.auto ? 'OTOMATIS · USULAN' : 'OPERATOR');
    info.querySelector('p').textContent = st.d;
    info.classList.add('buka');
    const tgt = st.lihat ? new THREE.Vector3(...st.lihat) : new THREE.Vector3(st.p[0], 0.8, st.p[2]);
    terbangKam = {t: 0, t0: controls.target.clone(), p0: camera.position.clone(), t1: tgt, p1: tgt.clone().add(new THREE.Vector3(...st.cam))};
  }
  function posLabel() {
    const w = canvas.clientWidth, h = canvas.clientHeight;
    for (const l of label) {
      V.copy(l.v).project(camera);
      const lihat = V.z < 1 && Math.abs(V.x) < 1.1 && Math.abs(V.y) < 1.1;
      l.d.style.display = lihat ? '' : 'none';
      if (lihat) l.d.style.transform = `translate(${((V.x + 1) / 2) * w}px, ${((1 - V.y) / 2) * h}px) translate(-50%,-100%)`;
    }
  }

  // KPIs and the scale panel, four times a second
  const kpis = $('.kpis');
  const KPI = [
    ['masuk', 'Ditimbang kosong'], ['tolakKosong', 'Kosong < 4,95 kg (ke truk)', 'ng'], ['kurang', 'Isi < 7,98 kg (diisi ulang)', 'ng'], ['dimuat', 'Dimuat ke truk'],
    [() => TRUK.filter((t) => DI_DALAM.includes(t.keadaan)).length, 'Truk di dalam'], ['hold', 'Ditahan di gate'], [() => `${angka(isiTangki)} kg`, 'Tangki timbun'],
  ];
  const kpiEl = KPI.map(([k, n, c]) => { const d = document.createElement('div'); d.className = 'kpi card' + (c ? ' ' + c : ''); const s = document.createElement('small'); s.textContent = n; const b = document.createElement('b'); d.append(s, b); kpis.append(d); return [k, b]; });
  // the Gate panel: the in lane's steps, the out lane, the logbook (spbe-gate's "fokus gate" flow)
  const gm = $('.gm'), gk = $('.gk'), lb = $('.lb');
  const el = (tag, cls, teks) => { const e = document.createElement(tag); if (cls) e.className = cls; if (teks != null) e.textContent = teks; return e; };
  function statusMasuk() {
    const g = gerbang.masuk;
    if (g.langkah === g.hold) return ['HOLD', 'hold'];
    if (g.langkah >= LANGKAH_MASUK.length) return [halamanSibuk(g.truk) ? 'Lolos, tunggu halaman' : 'Palang buka', 'ok'];
    return ['Memeriksa', ''];
  }
  function tulisGerbang() {
    const g = gerbang.masuk, t = g.truk;
    const [st, kelas] = t ? statusMasuk() : ['Kosong', 'diam'];
    const kepala = el('div', 'kepala', 'Masuk'); kepala.append(el('span', 'st ' + kelas, st));
    const isi = [kepala];
    if (t) {
      isi.push(el('div', 'sub', `${t.plat} · ${t === trukBongkar ? 'bongkar' : 'muat'} · ${t.sopir}${t.pt ? ' · ' + t.pt : ''}`));
      [...LANGKAH_MASUK.map(([n]) => n), 'Palang buka, jam masuk dicatat'].forEach((n, i) => {
        const d = el('div', 'lg' + (i < g.langkah ? ' ok' : i === g.langkah ? ' on' : ''));
        d.append(el('i', null, i < g.langkah ? '✓' : i === g.langkah ? (i === g.hold ? '!' : '›') : ''), el('span', null, n)); isi.push(d);
      });
      if (g.langkah === g.hold) isi.push(el('div', 'peringatan', g.hold === 0 ? 'Plat terbaca tidak cocok dengan tag RFID. Gate keeper memeriksa, lalu Izinkan dengan alasan.' : 'Wajah tidak cocok dengan kru kendaraan ini. Gate keeper memeriksa, lalu Izinkan dengan alasan.'));
    } else isi.push(el('div', 'sub', TRUK.some((x) => x.keadaan === 'antri') ? 'Truk lolos, menunggu giliran di parkir' : TRUK.some((x) => x.keadaan === 'datang') ? 'Truk mendekat, RFID membaca' : TRUK.some((x) => x.keadaan === 'luar' && x.jeda <= 0) ? 'Truk menunggu giliran lajur' : 'Belum ada truk di garis stop'));
    gm.replaceChildren(...isi);
    const k = gerbang.keluar.truk, kk = el('div', 'kepala', 'Keluar');
    const gkl = gerbang.keluar.langkah, tahapPj = pj?.tahap;
    kk.append(el('span', 'st ' + (k ? 'ok' : 'diam'), !k ? 'Kosong' : !ujb ? (palang.buka > 0.5 ? 'Palang buka' : 'Baca plat')
      : gkl === 'baca' ? (palang.buka > 0.5 ? 'Palang buka' : 'Baca RFID') : gkl === 'maju' ? 'Maju ke gate'
      : tahapPj === 'lihat' ? 'Cek muatan (CCTV)' : 'Dokumen ke AMT'));
    gk.replaceChildren(kk, el('div', 'sub', k ? `${k.plat} · kunjungan ditemukan` : `${angka(stat.keluarGate)} truk keluar sejak dibuka`));
    lb.replaceChildren(...(asli ? logAsli() : logbook).slice(0, 5).map((v) => { const r = el('tr'); r.append(el('td', null, v.plat), el('td', null, `${v.masuk} → ${v.keluar || 'di dalam'}`)); return r; }));
  }
  const tb = $('.tb'), rr = $('.rr');
  const BARIS = [['k0', 'Timbang kosong 1'], ['k1', 'Timbang kosong 2'], ['i0', 'Timbang isi 1'], ['i1', 'Timbang isi 2']];
  const barisEl = BARIS.map(([k, n]) => { const tr = tb.insertRow(); const a = tr.insertCell(), b = tr.insertCell(); const dot = document.createElement('span'); dot.className = 'dot'; a.append(dot, n); return [k, dot, b]; });
  function tulis() {
    for (const [k, b] of kpiEl) { const v = typeof k === 'function' ? k() : stat[k]; b.textContent = typeof v === 'number' ? angka(v) : v; }
    tulisGerbang(); tulisTangki();
    daftar.style.top = kpis.offsetTop + kpis.offsetHeight + 12 + 'px';  // below the KPI cards, however many rows they wrap to
    for (const [k, dot, td] of barisEl) { const r = bacaan[k]; dot.className = 'dot' + (r ? (r.ok ? ' ok' : ' ng') : ''); td.textContent = r ? kg(r.v) : '-'; }
    const rk = stat.nKosong ? stat.sumKosong / stat.nKosong : 0, ri = stat.nIsi ? stat.sumIsi / stat.nIsi : 0;
    const nv = nilaiSt(); for (const [k, r] of Object.entries(barisSt)) r.nl.textContent = nv[k];
    rr.textContent = rk && ri ? `Rata-rata kosong ${kg(rk)} · isi ${kg(ri)} · gas ±${kg(ri - rk)}` : 'Menunggu tabung pertama…';
  }

  // ---------- loop ----------
  let raf = 0, jalan = true, akhir = performance.now(), sisa = 0, tulisT = 0, waktu = 0;
  const ro = new ResizeObserver(() => { const w = host.clientWidth || 1, h = host.clientHeight || 1; renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix(); });
  ro.observe(host);
  // a warm start: run a few simulated minutes so the floor is busy when it first shows
  for (let i = 0; i < 60 * 240; i++) langkah(1 / 60);
  for (const k of Object.keys(stat)) if (k !== 't' && !k.startsWith('sum') && !k.startsWith('n')) stat[k] = 0;
  function frame(now) {
    raf = requestAnimationFrame(frame);
    const dt = Math.min(0.1, (now - akhir) / 1000); akhir = now; waktu += dt;
    sisa += dt;
    while (sisa >= 1 / 60) { langkah(1 / 60); sisa -= 1 / 60; }
    if (terbangKam) {
      terbangKam.t = Math.min(1, terbangKam.t + dt / 1.1);
      const f = 0.5 - 0.5 * Math.cos(Math.PI * terbangKam.t);
      controls.target.lerpVectors(terbangKam.t0, terbangKam.t1, f); camera.position.lerpVectors(terbangKam.p0, terbangKam.p1, f);
      if (terbangKam.t >= 1) terbangKam = null;
    }
    controls.update();
    gambarTabung(waktu, dt);
    renderer.render(scene, camera);
    posLabel();
    if ((tulisT -= dt) <= 0) { tulis(); tulisT = 0.25; }
  }
  controls.addEventListener('start', () => { terbangKam = null; });
  raf = requestAnimationFrame(frame);

  return {
    dataAsli, kunjungan,
    // real trucks, for tests: each truck's trip, how far along it (0..1), its visit and plate, and the road queues
    _asli: () => ({aktif: asli, antre: {RECEIVING: [...antreAsli.RECEIVING], DISPATCH: [...antreAsli.DISPATCH]},
      truk: TRUK.map((t) => ({keadaan: t.keadaan, f: t.j ? t.s / t.j.len : 0, kunj: t.kunj || null, plat: t.plat, x: t.g.position.x, z: t.g.position.z, tampak: t.g.visible}))}),
    // for tests (tools/spbe_live_desk.mjs): run the sim n seconds at once, and where the cylinders are
    _langkah(detik) { for (let i = 0; i < detik * 60; i++) langkah(1 / 60); },
    _keadaan: () => ({...stat, truk: TRUK.map((t) => t.keadaan), penjaga: pj?.tahap, keluar: gerbang.keluar.langkah}),
    _uji: () => ({loop: LOOP.isi.length, keadaan: LOOP.isi.reduce((o, e) => ((o[e.keadaan] = (o[e.keadaan] || 0) + 1), o), {}),
      pengisi: PENGISI.map((f) => (f.tabung ? f.tabung.mode + (f.tabung.t >= f.tabung.dur ? '!' : '') : '-')).join(','), operator: pengisi.map((p) => (p.tugas ? p.tugas.jenis[0] + p.tugas.f.i + ':' + p.tahap : '-')).join(','), masuk: MASUK.map((m) => m.jalur.isi.length), keluar: KELUAR.map((k) => k.jalur.isi.length), tanpaSegel: KELUAR.reduce((n, k) => n + k.jalur.isi.filter((e) => e.segel !== 2).length, 0), truk: [trukBongkar.keadaan, trukMuat.keadaan], stat: {...stat}}),
    pause() { if (jalan) { cancelAnimationFrame(raf); jalan = false; } },
    resume() { if (!jalan) { jalan = true; akhir = performance.now(); raf = requestAnimationFrame(frame); } },
    dispose() {
      cancelAnimationFrame(raf); jalan = false; ro.disconnect(); controls.dispose();
      scene.traverse((o) => { o.geometry?.dispose(); o.material?.dispose?.(); });
      for (const m of Object.values(mats)) m.dispose();
      for (const t of tekstur) t.dispose();
      renderer.dispose(); renderer.forceContextLoss();
      root.innerHTML = '';
    },
  };
}
