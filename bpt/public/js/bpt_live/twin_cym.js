// BPT Live: the 3D twin of a BPT (Bengkel Pemeliharaan Tabung) for the bpt app.
// Generated from the standalone demo (MotionClone/bpt-live/index.html) and kept as one mountable module:
// mount(host, {assetBase, snapshot, seed, onBack, onOpen, onSearch, onPeta}) -> {update, perintah, pause, resume, dispose}.
// It renders into a shadow root (no global CSS, no global listeners) and is sized by its host element.
// With an AutoERP snapshot the plant, stations, operators, station status and daily totals are real;
// the cylinders moving on the conveyors are always a simulation.
import * as THREE from 'three';
import {OrbitControls} from 'three/examples/jsm/controls/OrbitControls.js';

const CSS = `:host{--blue:#0455b5;--blue2:#2f6fd6;--red:#e5262b;--ink:#0f1b33;--muted:#6b7a99;--line:#e4e9f3;--card:#fff;--bg:#eef2fa;
  --auto:#7ef09b;--auto-ink:#137a3a;--manual:#ffd23f;--manual-ink:#8a6400;--shadow:0 6px 24px rgba(20,40,90,.10),0 1px 3px rgba(20,40,90,.08);
  --tb:clamp(170px, calc(100vh - 790px), 290px)}
*{box-sizing:border-box}
:host{display:block;overflow:hidden;background:var(--bg);font:13px/1.35 var(--font-stack, Inter, system-ui, sans-serif);color:var(--ink)}
canvas#c{position:absolute;inset:0;width:100%;height:100%;display:block;touch-action:none}
.card{background:var(--card);border-radius:14px;box-shadow:var(--shadow)}
.top{position:absolute;top:12px;left:16px;right:16px;height:54px;display:flex;align-items:center;gap:14px;padding:0 14px;z-index:5}
.top::after{content:"";position:absolute;left:14px;right:14px;bottom:0;height:3px;border-radius:3px;background:linear-gradient(90deg,var(--red),var(--blue))}
.top img{height:30px;mix-blend-mode:multiply}
.search{flex:1;max-width:420px;display:flex;align-items:center;gap:8px;background:#f3f6fb;border-radius:10px;padding:0 12px;height:36px;color:var(--muted)}
.search input{border:0;background:none;outline:none;flex:1;font:inherit;color:var(--ink)}
.sp{flex:1}
.site-id{white-space:nowrap;display:flex;align-items:center;gap:10px;border:1px solid var(--line);border-radius:10px;padding:5px 10px;background:#fff}
.site-id b{display:block;font-size:13px}.site-id small{color:var(--muted);font-size:11px}
.tag{background:var(--blue);color:#fff;border-radius:6px;font-size:10px;font-weight:700;padding:3px 6px;letter-spacing:.02em}
.contoh{background:#fff4d1;color:#8a6400;border-radius:999px;font-size:11px;font-weight:700;padding:4px 10px;letter-spacing:.04em}
.live{display:flex;align-items:center;gap:6px;background:#eafbf0;color:#137a3a;border-radius:999px;padding:4px 10px;font-weight:600;font-size:12px;font-variant-numeric:tabular-nums}
.live i{width:7px;height:7px;border-radius:50%;background:#22c55e;animation:pulse 1.4s infinite}
@keyframes pulse{50%{opacity:.3}}
.kpis{position:absolute;top:78px;left:16px;display:flex;gap:10px;z-index:4}
.kpi{padding:10px 14px;min-width:150px}
.kpi small{color:var(--muted);font-size:11px;display:flex;align-items:center;gap:6px}
.kpi b{font-size:22px;font-weight:700;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.kpi em{font-style:normal;font-size:11px;color:#16a34a;margin-left:6px;font-weight:600}
.kpi .s{color:var(--muted);font-size:11px}
.panel{position:absolute;top:78px;right:16px;width:330px;max-height:calc(100% - var(--tb) - 160px);overflow:auto;padding:14px;z-index:4}
.ph{display:flex;gap:10px;align-items:flex-start}
.ic{flex:0 0 38px;height:38px;border-radius:10px;background:#eaf1fd;color:var(--blue);display:grid;place-items:center;font-weight:800;font-size:11px}
.ey{font-size:10px;font-weight:700;color:var(--muted);letter-spacing:.06em;text-transform:uppercase}
.panel h3{margin:2px 0 0;font-size:16px}
.mut{color:var(--muted);font-size:12px}
.x{margin-left:auto;border:0;background:none;font-size:18px;color:var(--muted);cursor:pointer;line-height:1}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0}
.chip{font-size:11px;font-weight:600;border-radius:999px;padding:3px 9px;background:#f1f4f9;color:#44506a}
.chip.ok{background:#e7f8ee;color:#137a3a}.chip.auto{background:var(--auto);color:#0b4d24}.chip.man{background:var(--manual);color:#5c4300}
.chip.bad{background:#fde8e8;color:#b4161b}.chip.warn{background:#fff1e0;color:#a35400}.chip.rec::before{content:"● ";color:var(--red)}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:6px 0 10px}
.st{border:1px solid var(--line);border-radius:10px;padding:8px 10px}
.st small{color:var(--muted);font-size:11px}.st b{display:block;font-size:17px;font-variant-numeric:tabular-nums}
.pb{height:5px;border-radius:4px;background:#e8edf6;margin-top:5px;overflow:hidden}.pb i{display:block;height:100%;background:var(--blue2)}
.panel h4{margin:12px 0 6px;font-size:12px}
.row{display:flex;justify-content:space-between;gap:10px;padding:6px 0;border-bottom:1px solid #f0f3f8;font-size:12px}
.row span:first-child{color:var(--muted)}.row:last-child{border:0}
.li{display:flex;align-items:center;gap:8px;padding:6px 4px;border-radius:8px;cursor:pointer;font-size:12px}
.li:hover{background:#f4f7fc}.li .r{margin-left:auto}
.dot{width:8px;height:8px;border-radius:50%;flex:0 0 8px}
.tools{position:absolute;top:78px;right:356px;display:flex;flex-direction:column;gap:2px;padding:5px;z-index:4}
.tools button{width:34px;height:34px;border:0;background:none;border-radius:9px;cursor:pointer;color:#44506a;font-size:16px;display:grid;place-items:center}
.tools button:hover{background:#edf2fc;color:var(--blue)}
.tbl{position:absolute;right:16px;bottom:16px;width:420px;padding:10px 12px;z-index:4}
.tabs{display:flex;gap:4px;margin-bottom:6px}
.tabs button{border:0;background:none;font:inherit;font-weight:600;color:var(--muted);padding:5px 10px;border-radius:8px;cursor:pointer}
.tabs button.on{background:#edf2fc;color:var(--blue)}
.tabs small{margin-left:auto;align-self:center;color:var(--muted);font-size:11px}
table{width:100%;border-collapse:collapse;font-size:12px}
td,th{text-align:left;padding:5px 4px;border-bottom:1px solid #f0f3f8;white-space:nowrap}
th{font-size:10px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:.04em;position:sticky;top:0;background:#fff;z-index:1}
tbody tr{cursor:pointer}tbody tr:hover{background:#f6f8fc}
.tbody{max-height:var(--tb);overflow:auto;scrollbar-width:thin}
#pins{position:absolute;inset:0;pointer-events:none;z-index:3}
.pin{position:absolute;transform:translate(-50%,-100%);pointer-events:none;cursor:pointer;display:flex;flex-direction:column;align-items:center}
.pin .b{pointer-events:auto}
.pin:hover,.pin.on,.pin.open{z-index:1}
.pin .b{display:flex;align-items:center;gap:6px;background:#fff;border-radius:999px;padding:3px;box-shadow:var(--shadow);font-size:11px;font-weight:600;white-space:nowrap}
.pin .n{width:20px;height:20px;border-radius:50%;display:grid;place-items:center;font-size:10px;font-weight:800;color:#0f1b33}
.pin .t{display:none;padding-right:8px}
.pin:hover .t,.pin.on .t,.pin.open .t{display:inline}
.pin.on .b{outline:2px solid var(--blue2)}
.pin::after{content:"";width:2px;height:calc(10px + var(--lift, 0px));background:rgba(15,27,51,.35)}
.toast{position:absolute;left:50%;top:160px;transform:translateX(-50%);width:max-content;max-width:min(560px,92vw);text-align:center;background:var(--ink);color:#fff;border-radius:10px;padding:8px 14px;font-size:12px;z-index:9;opacity:0;transition:opacity .3s;pointer-events:none}
.toast.show{opacity:1}
.fail{position:absolute;inset:0;display:grid;place-items:center;padding:24px;text-align:center;background:var(--bg);color:var(--ink);font-size:15px;z-index:20}
@media (max-width:1100px){.kpi:nth-child(n+4){display:none}.tbl{display:none}}
@media (max-width:760px){
  .search,.contoh,.site-id small{display:none}.kpis{top:74px;left:16px;right:16px}.kpi{min-width:0;flex:1;padding:8px 10px}.kpi b{font-size:17px}.kpi:nth-child(n+3){display:none}
  .panel{top:auto;bottom:118px;left:16px;right:16px;width:auto;max-height:36vh}.tools{top:150px;right:16px}
}
.back{border:0;background:#f3f6fb;border-radius:10px;width:36px;height:36px;font-size:18px;line-height:1;cursor:pointer;color:var(--ink)}
.back:hover{background:#e8eef9}
.sim{color:var(--muted);font-weight:500}
@media (min-width:761px){.panel{right:auto;left:16px}.tools{right:auto;left:356px}.tbl{right:auto;left:16px}.kpis{left:416px;right:16px;flex-wrap:wrap;justify-content:flex-end}}
@media (min-width:761px) and (max-width:1000px){.kpi:nth-child(n+3){display:none}}@media (min-width:1101px) and (max-width:1199px){.kpi:nth-child(n+4){display:none}}.top::after{display:none}.top .search{visibility:hidden}
@media (min-width:1200px) and (max-width:1379px){.kpi:nth-child(n+5){display:none}}
@media (max-width:760px){.panel.lipat:not(:has([data-close]))>:not(.ph){display:none}.panel:not(:has([data-close])) .ph{cursor:pointer}.panel:not(:has([data-close])) .ph::after{content:"▾";margin-left:auto;align-self:center;font-size:18px;color:var(--muted)}.panel.lipat:not(:has([data-close])) .ph::after{content:"▴"}}
.tbl td:nth-child(2){white-space:normal}
`;
const HTML = `<canvas id="c"></canvas>
<div id="pins"></div>

<header class="top card">
  <button class="back" id="back" title="Kembali" aria-label="Kembali">←</button>
  <img id="logo" alt="PERTA PAS">
  <label class="search">⌕ <input id="q" placeholder="Cari tabung, nomor stasiun, truk…"></label>
  <span class="sp"></span>
  <div class="site-id" id="siteId"></div>
  <span class="contoh" id="contoh" title="Usulan · semua angka adalah data contoh">DATA CONTOH</span>
  <span class="live"><i></i>Live <span id="clock"></span></span>
</header>

<section class="kpis" id="kpis"></section>
<div class="tools card">
  <button id="zin" title="Perbesar">+</button>
  <button id="zout" title="Perkecil">−</button>
  <button id="home" title="Kembali ke tampilan BPT">⌂</button>
  <button id="plan" title="Denah (tampak atas)">▦</button>
</div>
<aside class="panel card lipat" id="panel"></aside>
<section class="tbl card">
  <div class="tabs"><button data-tab="st" class="on" id="tabSt">Stasiun</button><button data-tab="cy">Tabung</button><button data-tab="tr">Truk</button><small id="tblSite"></small></div>
  <div class="tbody" id="tbody"></div>
</section>
<div class="toast" id="toast" role="status" aria-live="polite"></div>

`;

export function mount(host, opts = {}) {
  const root = host.shadowRoot || host.attachShadow({mode: 'open'});
  root.innerHTML = `<style>${CSS}</style>${HTML}`;
  const ac = new AbortController(), on = (t, ev, fn, o) => t.addEventListener(ev, fn, {...o, signal: ac.signal});
  const byId = id => root.getElementById(id), ASSET = opts.assetBase || '', timers = {};


  // ---------- RBS rules (grams, so 0,05 kg steps stay exact) ----------
  const TARGET = 5000, PLATE = 50, NO_PLATE = 4950;
  const plates = g => g >= NO_PLATE ? 0 : Math.floor((TARGET - g) / PLATE);   // ≥ 4,95 kg needs no plate (client rule engine, gtm-os/lib/lpg/retest.py)
  const afkirReason = c => c.exp > 10 ? 'Pengembangan > 10%' : plates(c.w0) > 4 ? 'Butuh > 4 plat' : null;
  const finalW = c => c.w0 + plates(c.w0) * PLATE;
  const lolos = g => g >= 4950 && g <= 5050;
  const laneOf = g => { const n = plates(g); return n > 4 ? 'AFKIR' : n <= 0 ? 'OK' : 'PLAT'; };   // PAS exits; the plate count stays in the log
  console.assert(plates(4930) === 1 && plates(4960) === 0 && plates(4950) === 0 && plates(4940) === 1 && plates(4760) === 4 && plates(4750) === 5, 'plates');
  console.assert(afkirReason({w0: 4740, exp: 2}) && afkirReason({w0: 4900, exp: 10.5}) && !afkirReason({w0: 4880, exp: 3}), 'afkir');
  console.assert(lolos(finalW({w0: 4880})) && lolos(finalW({w0: 4760})) && lolos(finalW({w0: 5040})) && !lolos(5060), 'lolos');

  // ---------- seeded sample data ----------
  let seed = opts.seed ?? 20261013;
  const rng = () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const R = (a, b) => a + rng() * (b - a);
  const q2 = g => Math.round(g / 2) * 2;                           // the scale reads 0,002 kg (§5.14 p.46), so the kg shown is exactly what the rule used
  const W_LO = 4904, W_HI = 5040;                                  // passing cylinders weigh 4,904–5,04 kg: about 1 in 3 needs a plate (PLAT), the rest go OK
  function laneShares() {                                          // share of each PAS lane over the passing weights, so seeded and live lanes agree
    const sh = {OK: 0, PLAT: 0}; let n = 0;
    for (let g = W_LO; g <= W_HI; g += 2, n++) sh[laneOf(g)]++;
    for (const k in sh) sh[k] /= n; return sh;
  }
  console.assert(Math.abs(laneShares().PLAT - 1 / 3) < .02, 'PLAT is about a third of the passing cylinders');
  const kg = g => (g / 1000).toFixed(3).replace('.', ',');
  const mm = um => (um / 1000).toFixed(3).replace('.', ',');
  const pct = x => x.toFixed(1).replace('.', ',');
  const num = n => Math.round(n).toLocaleString('id-ID');
  const clock = (d = new Date()) => d.toLocaleTimeString('id-ID', {hour12: false}).replace(/\./g, ':');
  const DUE = (d => `${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear() + 5}`)(new Date());   // stamping: masa uji +5 years (§7.15 p.64)

  const PLANT = {code: 'CMG', name: 'BPT', area: 'Indonesia', plate: 'E', base: 1236, speed: 1.0};
  let DAY_TARGET = 2000;

  // BPT Ciayu's own 22 stations (Jesse 2026-11-03, from his hand-drawn floor plan): Panduan BPT 2025 §7's order on Ciayu's drawn
  // areas, with Pembersih Seal Tape before Test Valve, annealing after stamping (§7.16, R4 only) and sablon as its own station.
  // Stations the drawing leaves out stand inside the nearest drawn area. Index = station number. key: stable role id (Workstation
  // bpt_kunci); xy: plan point (x east, y north, m; the building is x -17.5..17.5, y -25 (front, Kantor) .. 25 (back, annealing));
  // path: the conveyor it stands on (none = off the line); ops: operators there; ring: floor ring radius (≥ 2 = a room, outline only).
  const ST = [
    {gone: true},                                                    // no station 0; kept so index = station number
    {key: 'bongkar', n: 'Membongkar dan Memuat Tabung', auto: false, ops: 2, xy: [-1.2, -6.8], dwell: 0, ring: 0, src: 'Truk SPBE · troli · Area Tabung'},
    {key: 'seleksi', n: 'Seleksi Tabung', auto: false, ops: 1, xy: [-2.6, -9.6], path: 'A', dwell: .7, ring: .9, src: 'Pemindai seri · timbangan digital'},
    {key: 'evak', n: 'Evakuasi Tabung', auto: true, ops: 0, xy: [-6.5, -5.0], path: 'A', dwell: .9, ring: 1, src: 'Mesin evakuasi gas · sensor tekanan'},
    {key: 'leak', n: 'Leak Test I', auto: true, ops: 0, xy: [-6.5, 3.4], path: 'A', dwell: 1, ring: 1, src: 'Bak test 5 stasiun · sensor tekanan'},
    {key: 'valve', n: 'Pelepasan Valve', auto: true, ops: 0, xy: [-8.4, 8.4], path: 'A', dwell: .7, ring: .55, src: 'Mesin buka/pasang valve'},
    {key: 'bersih', n: 'Pembersih Seal Tape', auto: false, ops: 1, xy: [9.8, -4.95], dwell: .7, ring: .9, src: 'Bangku pembersih seal tape'},
    {key: 'vtest', n: 'Test Valve', auto: false, ops: 1, xy: [5.7, -4.95], dwell: .7, ring: .9, src: 'Valve tester'},
    {key: 'press', n: 'Perbaikan Handguard dan Footring', auto: true, ops: 0, xy: [-10.6, 2.6], path: 'A', dwell: .7, ring: .5, src: 'Mesin press · kamera'},
    {key: 'hydro', n: 'Fungsional Test', auto: false, ops: 1, cam: 'CAM 1', xy: [-10.6, -2.6], path: 'A', dwell: 1.4, ring: 1.5, src: 'Kit audit S1 · CAM 1 · 8 stasiun'},
    {key: 'blast', n: 'Sand Blasting', auto: false, ops: 1, xy: [7.65, 5.5], path: 'BL', dwell: 1.4, ring: 1.4, src: 'Mesin sandblasting'},
    {key: 'ut', n: 'Tebal Plat', auto: false, ops: 1, xy: [7.65, .6], path: 'U', dwell: .6, ring: .45, src: 'Metal thickness gauge (ultrasonik)'},
    {key: 'dalam', n: 'Pemeriksaan Bagian Dalam Tabung', auto: false, ops: 1, xy: [7.65, -.4], path: 'U', dwell: .6, ring: .45, src: 'Kamera inspeksi'},
    {key: 'pas', n: 'Penimbangan', auto: true, ops: 0, cam: 'CAM 2', xy: [7.65, -8.9], path: 'U', dwell: .8, ring: .75, src: 'PERTA PAS · CAM 2 · 0,002 kg'},
    {key: 'las', n: 'Penambahan Plat Balancer', auto: false, ops: 3, xy: [14.2, -9.4], dwell: 1.4, ring: 2, src: 'Stasiun las · timbang ulang · 2 juru las + 1 operator troli'},
    {key: 'stamp', n: 'Stamping', auto: false, ops: 1, xy: [7.65, -13.1], path: 'OK', dwell: .6, ring: .6, src: 'Alat stamping · foto'},
    {key: 'anneal', n: 'Annealing', auto: false, ops: 1, xy: [4.0, 22.0], dwell: 1.4, ring: 0, src: 'Las sambungan · mesin annealing 640 °C'},
    {key: 'cat', n: 'Stasiun Cat', auto: false, ops: 2, xy: [13.4, 6.0], path: 'C', dwell: 1.4, ring: .95, src: 'Booth cat · konveyor gantung'},
    {key: 'sablon', n: 'Sablon', auto: false, ops: 1, xy: [-3.1, 10.4], path: 'F', dwell: .7, ring: .7, src: 'Meja sablon'},
    {key: 'seal', n: 'Seal Tape Valve', auto: false, ops: 2, xy: [7.3, -20.85], dwell: .6, ring: 2.3, src: '2 mesin seal tape · ruang ganti'},
    {key: 'pasang', n: 'Assy Valve', auto: true, ops: 0, xy: [-3.1, 4.9], path: 'F', dwell: .8, ring: .9, src: 'Mesin pasang valve · torsi meter'},
    {key: 'leak2', n: 'Leak Test II', auto: true, ops: 0, xy: [.4, 2.0], path: 'F', dwell: 1, ring: 1, src: 'Bak test 5 stasiun · sensor tekanan'},
    {key: 'akhir', n: 'Penimbangan Akhir · Uji Kualitas Cat', auto: true, ops: 1, xy: [.4, -5.6], path: 'F', dwell: .8, ring: .7, src: 'Timbangan inline · coating thickness tester'},
  ];
  const K = Object.fromEntries(ST.flatMap((s, i) => s.key ? [[s.key, i]] : []));   // role -> station number
  let OPERATORS = ST.reduce((a, s) => a + (s.ops || 0), 0);
  console.assert(ST.length === 23 && Object.keys(K).length === 22 && OPERATORS === 20, '22 stations, 20 operators');
  const PARAMS = {
    bongkar: [['Alat', 'Troli tangan (§5.23)'], ['Dok', 'Pintu Masuk · truk masuk & keluar'], ['Area', 'Area Tabung: terima & siap muat']],
    seleksi: [['Dicatat', 'Nomor seri + timbang awal (Tabel 4.2 #2)'], ['Kelas', 'R1–R4 (§7.3)']],
    evak: [['Selesai bila', 'Manometer 0, diulang (§7.4)'], ['Kavitas', '6 (§5.7)']],
    leak: [['Tekanan', '8 kg/cm² · terendam di bak test (§7.5)'], ['Dicek', 'Valve, las neck ring, las body'], ['Kavitas', '5 stasiun'], ['Bocor las sambungan', `R4 → ${ST[K.anneal].n} (stasiun ${K.anneal})`]],
    valve: [['Mesin', 'Buka/pasang valve, pneumatik (§5.8)'], ['Valve', `Ke ${ST[K.bersih].n} (stasiun ${K.bersih}), lalu ${ST[K.vtest].n} (stasiun ${K.vtest})`]],
    bersih: [['Alat', 'Sikat kawat · bangku kerja'], ['Valve', `Dari stasiun ${K.valve}, seal tape lama dibersihkan → stasiun ${K.vtest}`]],
    vtest: [['Tekanan', '12 kg/cm² · valve terendam (§7.7)'], ['Gagal', 'Valve afkir → diganti baru'], ['Kavitas', '6 (§5.9)']],
    press: [['Mesin', 'Press hidrolik (§5.11)'], ['Gagal', 'Perlu ganti / las → afkir (§7.8)']],
    hydro: [['Tekanan uji', '18,6 kg/cm² (§7.9)'], ['Tahan', '30 detik'], ['Batas pengembangan', '≤ 10 % (p²/p¹ × 100 %)'], ['Kavitas', '8 stasiun (§5.10)'],
      ['Operator', 'Di balik pagar · ear plug'], ['Gagal uji', 'Afkir → kandang'], ['Bukti', 'CAM 1 · foto per tabung']],
    blast: [['Neck ring', 'Ditutup cap karet (§7.10)'], ['Lolos', 'Tanpa sisa cat'], ['Mesin', 'Tertutup, konveyor gantung tembus (§5.2)']],
    ut: [['Alat', 'Metal thickness gauge ultrasonik (§5.18)'], ['Titik ukur', '4 · badan + lengkungan (§7.11)'], ['Minimum 3 kg', '1,905 mm (Tabel 7.2)']],
    dalam: [['Alat', 'Senter fleksibel · kamera inspeksi (§5.15)'], ['Gagal', 'Kotoran tak terangkat / korosi → afkir (§7.12)']],
    pas: [['Resolusi', '0,002 kg (§5.14)'], ['Target berat', '5,000 kg'], ['Plat balancer', '0,05 kg · maks 4 (§7.14)'],
      ['Jalur keluar', 'OK → stamping · PLAT → troli ke meja las · AFKIR → kandang'], ['Bukti', 'CAM 2 · foto timbangan']],
    las: [['Lokasi', 'Area Timbang · meja las'], ['Rumus plat', '⌊(5,000 − berat) ÷ 0,05⌋ · 0 jika ≥ 4,950 kg'], ['Las', '≥ 2 cm · juru las bersertifikat (§7.14)'],
      ['Angkut', 'Operator + troli, masuk & keluar']],
    stamp: [['Masa uji', '+5 tahun dari stempel terakhir (§7.15)'], ['Alat', 'Stamping manual (§5.13)']],
    anneal: [['Hanya', 'R4 · bocor di las neck ring, circum atau foot ring (§7.16)'], ['Suhu', '200 → 640 ± 10 °C, 6–8 menit; turun bertahap ke 200 °C, 14 menit total (§7.16 p.65)'],
      ['Mesin', 'Tungku terowongan konveyor rol 12 × 1,5 × 1,8 m, ±650 °C, burner LPG (§5.5 p.44)'], ['Zona', 'Ruang tersekat, ≥ 15 m dari evakuasi gas (§2.1 p.16)']],
    cat: [['Booth', 'Tirai air · konveyor gantung (§5.3)'], ['Tebal cat', '≥ 40 µm (Tabel 4.2 #16)'], ['Lalu', `${ST[K.sablon].n} (stasiun ${K.sablon})`]],
    sablon: [['Sablon', 'Logo PERTAMINA · inisial BPT 8 × 8 cm (§7.17)'], ['Neck ring', 'Dicat merah'], ['Gantungan', 'Tabung turun dari konveyor gantung cat di sini']],
    seal: [['Mesin', '2 mesin seal tape (meja kecil)'], ['Seal tape', 'Valve tirus · sisa 3–4 ulir (§7.18)'], ['Lokasi', 'Ruang ganti (bersama loker)'],
      ['Valve', `Dari peti OK stasiun ${K.vtest} → stasiun ${K.pasang}`]],
    pasang: [['Torsi', '11 Nm (Tabel 4.2 #19)'], ['Valve', `Sudah diseal tape di stasiun ${K.seal}`]],
    leak2: [['Tekanan', '8 kg/cm² · terendam di bak test (§7.19)'], ['Dicek', 'Valve, las neck ring, las body'], ['Kavitas', '5 stasiun']],
    akhir: [['Berat', 'Sesuai spesifikasi tabung (Tabel 4.2 #21 p.28)'], ['Rentang lolos', '4,950–5,050 kg (aturan RBS)'],
      ['Uji kualitas cat', 'Sampel per SNI 1452 · cross cut (Tabel 4.2 #22 p.28, Lampiran 1.1 p.89)'], ['Tebal cat', '≥ 40 µm (Tabel 4.2 #16 p.27)'], ['Lalu', `Dimuat ke truk (stasiun ${K.bongkar})`]],
  };
  const HASIL = {                                                  // the log line each station writes, with the standard's numbers
    bongkar: () => 'Diterima dari SPBE',
    seleksi: () => 'Kelas R3 · seri terbaca',
    evak: () => 'Manometer 0',
    leak: () => '8 kg/cm² · tanpa bocor',
    valve: () => 'Valve dilepas',
    bersih: () => 'Seal tape lama dibersihkan',
    vtest: () => '12 kg/cm² · rapat',
    press: () => 'Sesuai standar',
    hydro: c => `18,6 kg/cm² · 30 dtk · p²/p¹ ${pct(c.exp)} %${c.exp > 10 ? ' · gagal' : ''}`,
    blast: () => 'Bersih',
    ut: c => `min ${mm(c.tp)} mm (≥ 1,905)`,
    dalam: () => 'Bersih',
    pas: (c, n) => `${kg(c.w0)} kg → ${n > 4 ? 'afkir' : n > 0 ? n + ' plat' : 'tanpa plat'}`,
    las: (c, n) => `${n} plat · ${kg(finalW(c))} kg`,
    stamp: () => `Masa uji s.d. ${DUE}`,
    anneal: () => 'Las sambungan · 640 ± 10 °C · 14 menit',   // §7.16 p.65; R4 only, so the simulated cylinders never pass it
    cat: c => `${c.thick} µm (≥ 40)`,
    sablon: () => 'Logo PERTAMINA · inisial BPT · neck ring merah',
    seal: () => 'Seal tape · valve tirus · sisa 3–4 ulir',
    pasang: () => 'Torsi 11 Nm',
    leak2: () => '8 kg/cm² · tanpa bocor',
    akhir: c => `${kg(finalW(c))} kg · cat ${c.thick} µm`,
  };
  // ---------- AutoERP data (BPT app): the real plant, stations and daily totals; the moving cylinders stay a simulation ----------
  let data = null, bpt = null;
  const esc = s => String(s ?? '').replace(/[&<>"']/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[ch]));
  const DOWN = {Off: {txt: 'Mati', col: '#9aa3ad'}, Problem: {txt: 'Gangguan', col: '#ff6b6b'}, Maintenance: {txt: 'Perawatan', col: '#f6a24a'}, Setup: {txt: 'Persiapan', col: '#7fb0ff'}};
  function applyData(snap) {
    data = snap;
    // a record goes to the twin station of its role (kunci, Workstation.bpt_kunci), not of its number: a BPT may hold another
    // layout's stations (PT Sumedang Indah's 14, a map copy of it), where number 9 is Seal Tape Katup, not the sandblaster.
    // A role this twin doesn't have is left out; a record without kunci (older server) keeps the old rule, by number. no is
    // kept for what is keyed by the record's number (per_station, Asisten's stasiun); a field the record leaves out (a map
    // copy's name, mode, operators) keeps the twin's own
    for (const w of snap.stations || []) {
      const st = ST[w.kunci ? ST.findIndex(s => s.key === w.kunci) : w.no]; if (!st || st.gone) continue;
      Object.assign(st, {no: w.no, down: DOWN[w.status] || null, ws: w.workstation});
      if (w.name) st.n = w.name;
      if (w.auto != null) st.auto = w.auto;
      if (w.operators != null) st.ops = w.operators;
    }
    const p = snap.plant || {};
    Object.assign(PLANT, {name: p.name || PLANT.name, code: p.kode || PLANT.code, area: p.area || PLANT.area});
    if (p.target) DAY_TARGET = p.target;
    if (snap.kpis) OPERATORS = snap.kpis.operators;
    if (bpt) Object.assign(bpt, {name: PLANT.name, code: PLANT.code, area: PLANT.area});
  }
  if (opts.snapshot) applyData(opts.snapshot);

  const hasil = (c, k) => HASIL[ST[k].key](c, plates(c.w0));

  // ---------- three.js basics ----------
  const canvas = byId('c');
  let renderer;
  try { renderer = new THREE.WebGLRenderer({canvas, antialias: true, stencil: true}); }
  catch (e) { root.innerHTML = `<style>${CSS}</style><div class="fail">Tampilan 3D butuh WebGL. Buka di Chrome, Edge atau Safari versi terbaru.</div>`; return {update() {}, pause() {}, resume() {}, dispose() {}}; }
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  const scene = new THREE.Scene();
  scene.background = new THREE.Color('#e9eef8');
  scene.fog = new THREE.Fog('#e9eef8', 260, 520);
  const camera = new THREE.PerspectiveCamera(35, 1, 1, 1000);   // near 1 m keeps the floor decals free of z-fighting
  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true; controls.maxPolarAngle = 1.25; controls.minDistance = 6; controls.maxDistance = 260;
  scene.add(new THREE.HemisphereLight('#ffffff', '#c6d2ea', 1.25));
  const sun = new THREE.DirectionalLight('#ffffff', 1.7);
  sun.castShadow = true; sun.shadow.mapSize.set(3072, 3072);
  Object.assign(sun.shadow.camera, {left: -46, right: 46, top: 46, bottom: -46, near: 1, far: 170});   // the 35 × 50 m building and its dock
  sun.shadow.bias = -0.0005;
  scene.add(sun, sun.target);

  const V = (x, y, z) => new THREE.Vector3(x, y, z);
  const M = (c, o = {}) => new THREE.MeshStandardMaterial({color: c, roughness: .8, metalness: .03, ...o});
  const mat = {
    white: M('#fbfcff'), wall: M('#f7f9fd'), blue: M('#0455b5'), blue2: M('#2f6fd6'), frame: M('#cdd8ec'),
    dark: M('#1e2534'), steel: M('#b9c0cb', {metalness: .5, roughness: .35}), glass: M('#bfe0ff', {transparent: true, opacity: .35, depthWrite: false}),
    yg: M('#b9c24f'), hydro: M('#24468f'), dkgreen: M('#2f5e43'), booth: M('#8e9a4a'), filter: M('#e6e4d6'),
    orange: M('#e8642a'), skin: M('#e7c3a0'), slab: M('#f3f6fb'), ground: M('#e2e8f3'), pad: M('#ebf0f8'), road: M('#d0d8e6'),
    tree: M('#8fd3a5', {flatShading: true}), trunk: M('#c2ab8f'), red: M('#e5262b'), redT: new THREE.MeshBasicMaterial({color: '#e5262b', transparent: true, opacity: .14}),
    locker: M('#8fa9c9'), locker2: M('#7f9bbf'), bench: M('#b98d5a'),
    canopy: M('#c9d27a', {transparent: true, opacity: .18, depthWrite: false}), cyl: M('#ffffff', {roughness: .45}),
    screen: M('#0d3a7a', {emissive: '#1d5fc0', emissiveIntensity: .7}),
    tank: M('#c9d3e3', {metalness: .3, roughness: .4}), pit: M('#4a5262', {roughness: .9}), meter: M('#f2c230'),
    camLed: new THREE.MeshBasicMaterial({color: '#e5262b'}), okLamp: new THREE.MeshBasicMaterial({color: '#3ee07a'}),
    amber: new THREE.MeshBasicMaterial({color: '#ffb020'}), spark: new THREE.MeshBasicMaterial({color: '#ffe08a'}),
    green: M('#196641'), brass: M('#c9a24a', {metalness: .6}), b3: M('#d83438'), lid: M('#8a1c1f'),                       // Pertamina green 2245 C (§8.1); B3 bins
    water: M('#5fa8d8', {transparent: true, opacity: .5, depthWrite: false, roughness: .15}), guard: M('#e8af35', {transparent: true, opacity: .28, depthWrite: false}),
    zone: M('#e2c044', {roughness: .9}), evak: M('#2fa35a', {roughness: .9}),                                              // floor lines: the drawing's areas, the evacuation route
  };
  const COL = {auto: '#7ef09b', manual: '#ffd23f', cam: '#22d3ee'};
  function box(w, h, d, m, x = 0, y = 0, z = 0, parent) {
    const o = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), m);
    o.position.set(x, y + h / 2, z); o.castShadow = o.receiveShadow = true;
    parent && parent.add(o); return o;
  }
  function tileTexture(fill, line, rx, ry) {
    const cv = document.createElement('canvas'); cv.width = cv.height = 64;
    const g = cv.getContext('2d'); g.fillStyle = fill; g.fillRect(0, 0, 64, 64); g.strokeStyle = line; g.lineWidth = 3; g.strokeRect(0, 0, 64, 64);
    const t = new THREE.CanvasTexture(cv); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(rx, ry); t.colorSpace = THREE.SRGBColorSpace; return t;
  }

  // 3 kg "melon" cylinder: body, shoulder, valve collar.
  const cylGeo = new THREE.LatheGeometry([[0, 0], [.15, 0], [.155, .03], [.17, .06], [.17, .36], [.15, .42], [.1, .46], [.06, .47], [.06, .5], [.1, .5], [.1, .6], [.085, .6], [.085, .52], [0, .52]]
    .map(([x, y]) => new THREE.Vector2(x * 1.3, y * 1.3)), 14);
  const valveGeo = new THREE.CylinderGeometry(.045, .05, .13, 10).translate(0, .74, 0);   // brass valve standing in the handguard
  const ringGeo = new THREE.CylinderGeometry(.1, .1, .09, 14).translate(0, .645, 0);      // neck ring (valve boss) under the handguard, red after sablon (§7.17 p.65)
  const C_OLD = new THREE.Color('#8e9c64'), C_BARE = new THREE.Color('#9aa3ad'), C_NEW = new THREE.Color('#a6d93b'), C_AFKIR = new THREE.Color('#d4554c'), C_HIDE = new THREE.Matrix4().makeScale(0, 0, 0);

  // ---------- plan (Ciayu's hand-drawn floor plan scaled to 35 x 50 m; blender x,y → three x,-z). Every conveyor is a straight run. ----------
  const BELT = .55, BELT_V = 1.6, GAP = .9, W = .52, HANG_Y = 2.8;
  const B = (x, y, h = BELT) => V(x, h, -y);
  class Path {
    constructor(pts, opt = {}) {
      const h = opt.h ?? BELT; this.p = pts.map(([x, y]) => B(x, y, h)); this.cum = [0];
      for (let i = 1; i < this.p.length; i++) this.cum.push(this.cum[i - 1] + this.p[i].distanceTo(this.p[i - 1]));
      this.len = this.cum[this.cum.length - 1]; this.stops = []; this.chain = []; Object.assign(this, opt);
    }
    seg(d) { let i = 1; while (i < this.cum.length - 1 && this.cum[i] < d) i++; return i; }
    at(d, out = V(0, 0, 0)) { const i = this.seg(d), a = this.cum[i - 1]; return out.lerpVectors(this.p[i - 1], this.p[i], Math.min(1, Math.max(0, (d - a) / (this.cum[i] - a)))); }
    dir(d) { const i = this.seg(d); return this.p[i].clone().sub(this.p[i - 1]).normalize(); }
    dOf(x, y) {                                  // distance along the path of the point nearest plan (x, y)
      const q = B(x, y); let best = 0, bd = Infinity;
      for (let i = 1; i < this.p.length; i++) {
        const a = this.p[i - 1], ab = this.p[i].clone().sub(a), L = ab.length();
        const t = Math.min(L, Math.max(0, q.clone().sub(a).dot(ab) / L)), dd = a.clone().addScaledVector(ab, t / L).distanceTo(q);
        if (dd < bd - 1e-6) { bd = dd; best = this.cum[i - 1] + t; }
      }
      return best;
    }
  }
  // §7 order on Ciayu's drawn areas. Line A: the truck's tabung come in from Pintu Masuk along the corridor into Area Tabung (seleksi),
  // west to the Evakuasi TBG column and north through it and Leak Test I, Pelepasan Valve at its exit, then south through the Fungsional
  // Test box (press, then the 8-head hydro). There a worker hangs them on the sandblast's overhead chain (BL), which crosses the hall
  // over the other lines and runs south through the Sand Blasting machine; they come off it at its exit (U: tebal plat, bagian dalam)
  // and run between Test Valve and Pembersih to the PAS in Area Timbang. The PAS sends OK down to stamping in the corridor and onto the
  // paint chain (C: up the L-shaped Stasiun Cat, west to the Sablon box), PLAT east to the troli (meja las), AFKIR west into its cage.
  // Off the paint chain the floor run F takes them past sablon, Assy Valve, Leak Test II and the final weigh in Area Tabung, then
  // back along the corridor to the truck at Pintu Masuk. trim0/trim1: the belt starts/ends beside the point (a branch, a cage).
  const PATHS = {
    A: new Path([[-16.9, -12.0], [-2.6, -12.0], [-2.6, -8.6], [-6.5, -8.6], [-6.5, 8.4], [-10.6, 8.4], [-10.6, -7.2]], {chain: [1, 2, 3, 4, 5, 6]}),
    afkirH: new Path([[-10.6, -7.2], [-10.6, -8.95]], {trim0: 1, trim1: 1}),                // uji tekan rejects: on from line A's end, south into their cage
    BL: new Path([[-9.9, -7.8], [4.0, -7.8], [4.0, 10.7], [7.65, 10.7], [7.65, 1.6]], {hang: true}),   // overhead sandblast chain, z 2.8
    U: new Path([[7.65, 1.6], [7.65, -8.9]], {chain: [1]}),                                    // blast exit to the PAS
    OK: new Path([[7.65, -8.9], [7.65, -14.3]], {trim0: 1}),                                  // no plates (and welded ones from the troli): stamping, then the paint hook
    PLAT: new Path([[7.65, -8.9], [10.0, -8.9]], {trim0: 1}),                                 // 1–4 plates: waits at the end for the troli
    afkirP: new Path([[7.65, -8.9], [5.9, -8.9]], {trim0: 1, trim1: 1}),                      // > 4 plates: west into the PAS cage
    C: new Path([[8.3, -14.9], [13.4, -14.9], [13.4, 14.3], [-3.1, 14.3], [-3.1, 11.6]], {hang: true}),   // overhead paint chain, unhooked at the Sablon box
    F: new Path([[-3.1, 11.6], [-3.1, 4.0], [.4, 4.0], [.4, -15.4], [-16.9, -15.4]], {chain: [1, 2, 3, 4]}),   // finishing run, ends inside Pintu Masuk
  };
  const STXY = ST.map(s => s.xy || [0, 0]);
  const lineOf = k => ST[k].path;
  const OFFLINE = ST.flatMap((s, k) => s.gone || s.path ? [] : [k]);   // bongkar, bench steps, meja las, annealing, seal tape: not on a conveyor
  const stop = (pn, x, y, k) => PATHS[pn].stops.push({d: PATHS[pn].dOf(x, y), k});
  ST.forEach((s, k) => s.path && stop(s.path, ...s.xy, k));
  stop('BL', 7.65, 1.6, 'unhook'); stop('C', -3.1, 11.6, 'unhook');    // lifted off a hook onto the floor run below
  Object.values(PATHS).forEach(p => p.stops.sort((a, b) => a.d - b.d));
  for (const [pn, P] of Object.entries(PATHS)) {                   // §7 order: along every run the numbered stops only go up
    const ks = P.stops.map(s => s.k).filter(k => typeof k === 'number');
    console.assert(ks.every((k, i) => !i || k > ks[i - 1]), `§7 order on ${pn}: ${ks}`);
  }
  const STPOS = STXY.map(([x, y]) => B(x, y, 0));
  const STDIR = STXY.map(([x, y], k) => { const p = PATHS[lineOf(k)]; return p ? p.dir(p.dOf(x, y) + .01) : V(0, 0, 1); });
  const END = {A: 'hook', OK: 'hook', F: 'truck', PLAT: 'pickup', afkirH: 'cage', afkirP: 'cage'};   // what waits for a cylinder at the end of each run
  const HOOK = {A: 'BL', OK: 'C'};                                  // a worker hangs the lane's front cylinder on this chain
  const NEXT = {BL: 'U', C: 'F'};                                   // the floor run a chain drops its cylinders onto
  // bak test: a tank sunk in a floor pit round the chain, its rim just under the chain bed, water just under the rim, ±TANK along the line. A lift cradle
  // at the stop takes the cylinder DIP_D down (valve top, 0.805 over its base, 5 cm under the water) and back up; short bridges of bed
  // run from each tank end to the cradle (±CRADLE). DIP_D moves ≤ .19 m a frame at dt .05, under the hand-off tween's 0.2 m.
  const DIP = new Set([K.leak, K.leak2]), DIP_D = .96, TANK = 1.0, CRADLE = .27, RIM = BELT - .06, WATER = RIM - .04;
  const dipOf = (k, wait) => { const f = 1 - wait / ST[k].dwell; return DIP_D * Math.min(1, 4 * f, 4 * (1 - f)); };   // down 25 %, hold 50 %, up 25 % of the dwell
  const HOLE = {stencilWrite: true, stencilFunc: THREE.NotEqualStencilFunc, stencilRef: 1};   // floor layers skip the pixels a pit opening marked
  Object.assign(mat.slab, HOLE); Object.assign(mat.pad, HOLE); Object.assign(mat.ground, HOLE);
  const OK_DROP = PATHS.OK.dOf(7.65, -12.3);                        // where the troli sets welded cylinders back on the OK lane, ahead of stamping
  // meja las at the east end of Area Timbang: incoming pallet, two weld tables, done pallet
  const GD = {antre: B(11.9, -8.55, 0), siap: B(14.2, -8.55, 0), tables: [B(16.0, -8.4, .76), B(16.0, -9.9, .76)]};
  const PORTER = {cap: 12, v: 2.0, tick: .15, turn: 5};           // ONE troli operator does every carry, on one loop; turns at most 5 rad/s
  // loop on the walkway south of Area Timbang (y -11.25): PLAT lane end -> meja las -> OK lane at (7.65, -12.3) -> back. The cart rides
  // in front of him; he faces north at the PLAT lane and the pallets, south at the OK lane, and backs from the pallets to the OK lane
  // (`rev`), so the cart never swings over a conveyor. At each stop he faces PARK.
  const PARK = {plat: Math.PI / 2, gudang: Math.PI / 2, ok: -Math.PI / 2};
  const WALK = {
    platToGudang: new Path([[10.0, -11.25], [13.05, -11.25]], {h: 0}),
    gudangToOk: new Path([[13.05, -11.25], [8.6, -11.25]], {h: 0, rev: [1]}),
    okToPlat: new Path([[8.6, -11.25], [10.0, -11.25]], {h: 0}),
  };
  const grid = (ctr, i, out) => out.set(ctr.x - .675 + (i % 4) * .45, .12 + Math.floor(i / 12) * .8, ctr.z - .45 + Math.floor(i / 4) % 3 * .45);
  // two afkir cages: the drawing puts the uji tekan (Fungsional Test, west) and the PAS (Area Timbang, east) 18 m apart, so each reject
  // lane stays short and crosses nothing. 7 slots each; the slots where the lane drops cylinders in stay free.
  const CAGES = [B(-10.6, -9.6, 0), B(5.3, -8.9, 0)], CAGE = CAGES[0];
  const CAGE_XY = [
    [[-11.15, -10.15], [-10.6, -10.15], [-10.05, -10.15], [-11.15, -9.6], [-10.05, -9.6], [-11.15, -9.05], [-10.05, -9.05]],
    [[4.75, -8.35], [5.3, -8.35], [5.85, -8.35], [4.75, -8.9], [4.75, -9.45], [5.3, -9.45], [5.85, -9.45]],
  ];
  // one door (Pintu Masuk, west wall): the masuk truck docks at the intake (y -12.0), the keluar truck at the finishing run (y -15.4).
  // Both come up the west road, back in rear-first (cab out), and leave south; only one truck manoeuvres at a time. h -.14 = the yard surface.
  const TRUCK_PATHS = {
    in: [new Path([[-36, -70], [-36, -8.0], [-30.0, -12.0], [-20.6, -12.0]], {h: -.14, rev: [2, 3]}), new Path([[-20.6, -12.0], [-30.5, -12.0], [-33.0, -15.0], [-33.0, -70]], {h: -.14})],
    out: [new Path([[-36, -70], [-36, -11.4], [-30.0, -15.4], [-20.6, -15.4]], {h: -.14, rev: [2, 3]}), new Path([[-20.6, -15.4], [-30.5, -15.4], [-33.0, -18.4], [-33.0, -70]], {h: -.14})],
  };
  // status lamps on a post beside the line ([plan x, y, post height]) where no frame or machine stands over the stop; akhir has its own okLamp
  const LAMP = {seleksi: [-3.2, -9.6], press: [-11.2, 2.6], hydro: [-10.15, -1.15, 2.48], ut: [7.0, .6], dalam: [7.0, -.4], stamp: [6.9, -13.7], sablon: [-2.5, 10.4]};
  // overhead chain posts: none on a floor run or in Area Timbang's walkway and meja las (hung from the roof there)
  const CLEAR = [[5.0, -12.2, 17.5, -7.6]];
  const L3 = new THREE.Line3(), q3 = V(0, 0, 0);
  const postBlocked = q => CLEAR.some(([x0, y0, x1, y1]) => q.x > x0 && q.x < x1 && -q.z > y0 && -q.z < y1) || Object.values(PATHS).some(P => !P.hang && P.p.some((b, i) =>
    i > 0 && L3.set(P.p[i - 1].clone().setY(0), b.clone().setY(0)).closestPointToPoint(q.clone().setY(0), true, q3).distanceTo(q.clone().setY(0)) < .75));
  const firstStop = (pn, d) => { const i = PATHS[pn].stops.findIndex(s => s.d > d + 1e-6); return i < 0 ? PATHS[pn].stops.length : i; };

  // ---------- world ----------
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(1400, 1000), mat.ground);
  ground.rotation.x = -Math.PI / 2; ground.position.y = -.17; ground.receiveShadow = true; scene.add(ground);
  const floors = {
    kantor: new THREE.MeshStandardMaterial({map: tileTexture('#ece7dd', '#d8d0c1', 22, 9), roughness: .85}),
    ganti: new THREE.MeshStandardMaterial({map: tileTexture('#e6ecf4', '#cfd8e5', 13, 9), roughness: .85}),
    anneal: new THREE.MeshStandardMaterial({map: tileTexture('#ddd5cb', '#c9bfb1', 29, 6), roughness: .85}),
    komp: new THREE.MeshStandardMaterial({map: tileTexture('#f1dc7a', '#dcc560', 6, 6), roughness: .85}),
  };
  const unitBox = new THREE.BoxGeometry(1, 1, 1), rollerGeo = new THREE.CylinderGeometry(1, 1, 1, 6).rotateZ(Math.PI / 2);
  const PARTS = {
    roller: [rollerGeo, mat.steel], bed: [unitBox, M('#2b3140', {roughness: .5})], railG: [unitBox, M('#3f8a52')], railY: [unitBox, mat.yg],
    ohrail: [unitBox, M('#2b2f38')], ohpost: [unitBox, M('#56607a')],
  };

  const trees = [];
  // brand PNGs next to this page (bpt-overhaul/blender/make_sign.py); over file:// Chrome needs --allow-file-access-from-files
  function papan() {                                   // the board's logos with this BPT's lines in the middle panel
    const cv = Object.assign(document.createElement('canvas'), {width: 2000, height: 600}), g = cv.getContext('2d');
    const t = Object.assign(new THREE.CanvasTexture(cv), {colorSpace: THREE.SRGBColorSpace, anisotropy: 4});
    const img = new Image();
    img.onload = () => {
      g.drawImage(img, 0, 0, 2000, 600); g.fillStyle = '#fff'; g.fillRect(408, 15, 1184, 570);
      g.fillStyle = '#000'; g.textAlign = 'right';
      const line = (txt, y, px, w = 900) => { g.font = `${w} ${px}px "Arial Narrow", Arial, sans-serif`; let f = px;
        while (g.measureText(txt).width > 1110 && f > 20) g.font = `${w} ${--f}px "Arial Narrow", Arial, sans-serif`; g.fillText(txt, 1568, y); };
      line(PLANT.name.toUpperCase().replace(/^PT /, 'PT. '), 152, 110);
      line('BENGKEL PEMELIHARAAN TABUNG LPG 3 KG', 238, 58, 700);
      line('( RETEST, REPAIR & REPAINT PLANT )', 322, 70, 700);
      line(`BPT-${PLANT.code}`, 400, 58, 700);
      line('NO. NIR : X.X.XXXXXX', 470, 70, 700);
      line(PLANT.area, 545, 58, 700);
      t.needsUpdate = true;
    };
    img.src = ASSET + 'board_bpt.png';
    return t;
  }
  function papanTruk() {                               // the truck board's lower three lines (name, NIR, address) for this BPT
    const cv = Object.assign(document.createElement('canvas'), {width: 2800, height: 700}), g = cv.getContext('2d');   // 10 px/cm
    const t = Object.assign(new THREE.CanvasTexture(cv), {colorSpace: THREE.SRGBColorSpace, anisotropy: 4});
    const img = new Image();
    img.onload = () => {
      // make_sign.py: green panel x 60-220 cm, these lines Arial Narrow at x 66 cm, cap 5 cm (70 px), cap tops 36/46.5/57 cm
      g.drawImage(img, 0, 0, 2800, 700); g.fillStyle = '#c1d137'; g.fillRect(605, 335, 1590, 360);
      g.fillStyle = '#000';
      const line = (txt, y) => { let f = 70; do g.font = `400 ${f--}px "Arial Narrow", Arial, sans-serif`; while (g.measureText(txt).width > 1480 && f > 20); g.fillText(txt, 660, y); };
      line(PLANT.name.toUpperCase().replace(/^PT /, 'PT. '), 410);
      line('NIR : X.X.XXXXXX', 515);
      line(`Jl. ........................................  ${PLANT.area.split(',')[0]}`, 620);
      t.needsUpdate = true;
    };
    img.src = ASSET + 'truck_board_pso.png';
    return t;
  }
  const tex = src => Object.assign(new THREE.TextureLoader().load(ASSET + src), {colorSpace: THREE.SRGBColorSpace, anisotropy: 4});
  const TEX = {bpt: data ? papan() : tex('board_bpt.png'), safety: tex('board_safety.png'), apar: tex('apar_sign.png'), pso: data ? papanTruk() : tex('truck_board_pso.png'), flam: tex('flammable.png')};
  function teks(w, h, bg, fg, lines) {                 // a sign painted on a canvas: lines of [text, px, y, weight]
    const cv = Object.assign(document.createElement('canvas'), {width: w, height: h}), g = cv.getContext('2d');
    g.fillStyle = bg; g.fillRect(0, 0, w, h); g.fillStyle = fg; g.textAlign = 'center'; g.textBaseline = 'middle';
    for (const [t, px, y, wt = 800] of lines) { let f = px; do g.font = `${wt} ${f--}px Inter, Arial, sans-serif`; while (g.measureText(t).width > w * .92 && f > 8); g.fillText(t, w / 2, y); }
    return Object.assign(new THREE.CanvasTexture(cv), {colorSpace: THREE.SRGBColorSpace, anisotropy: 4});
  }
  TEX.panas = teks(256, 128, '#101418', '#ff6a2a', [['640 °C', 64, 66]]);   // the annealing furnace's display (§7.16: 640 ± 10 °C)
  if (typeof data === 'undefined' || !data) {         // standalone: the two board PNGs are painted for PT Sumedang Indah; Desk paints the BPT's own
    const nama = PLANT.name.toUpperCase().replace(/^PT /, 'PT. ');
    TEX.bpt = teks(1000, 300, '#ffffff', '#000000', [[nama, 60, 58, 900], ['BENGKEL PEMELIHARAAN TABUNG LPG 3 KG', 34, 118, 700], ['( RETEST, REPAIR & REPAINT PLANT )', 34, 164, 700],
      [`BPT-${PLANT.code} · NO. NIR : X.X.XXXXXX`, 30, 214, 700], [PLANT.area, 30, 260, 700]]);
    TEX.pso = teks(1400, 350, '#c1d137', '#000000', [[nama, 70, 90], ['NIR : X.X.XXXXXX', 56, 185, 500], [`Jl. ........................  ${PLANT.area.split(',')[0]}`, 56, 270, 500]]);
  }
  // an image board w x h centred on pos, facing yaw (0 = plan south), on a backing plate (none: the image is all there is)
  function board(parent, t, w, h, pos, yaw, back) {
    const g = new THREE.Group(), p = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({map: t, alphaTest: .5}));
    p.position.z = .03; g.add(p);
    if (back) box(w + .06, h + .06, .04, back, 0, -h / 2 - .03, 0, g);
    g.position.copy(pos); g.rotation.y = yaw; parent.add(g); return g;
  }
  function cyl(r, h, m, x = 0, y = 0, z = 0, parent) {
    const o = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, 16), m);
    o.position.set(x, y + h / 2, z); o.castShadow = o.receiveShadow = true; parent && parent.add(o); return o;
  }
  function person(parent, x, z) {                  // operator in the orange Dragon Fire uniform, white placket stripe, orange helmet (§10.1 p.85); faces local +x
    const g = new THREE.Group();
    const body = new THREE.Mesh(new THREE.CapsuleGeometry(.22, .62, 4, 10), mat.orange); body.position.y = .55;
    const strip = new THREE.Mesh(new THREE.BoxGeometry(.03, .5, .06), mat.white); strip.position.set(.21, .62, 0);
    const head = new THREE.Mesh(new THREE.SphereGeometry(.16, 12, 10), mat.skin); head.position.y = 1.12;
    const helm = new THREE.Mesh(new THREE.SphereGeometry(.18, 12, 8, 0, Math.PI * 2, 0, Math.PI / 2), mat.orange); helm.position.y = 1.16;
    [body, strip, head, helm].forEach(m => { m.castShadow = true; g.add(m); });
    g.position.set(x, 0, z); parent.add(g); return g;
  }
  function makeTruck(out) {                           // red PSO truck: name board on both bed sides, flammable diamond under it (Gambar 4.3 p.30)
    const g = new THREE.Group();
    box(7.0, .3, 1.9, mat.dark, .75, .5, 0, g);
    box(5.2, .12, 2.3, mat.frame, -.1, .8, 0, g);
    for (const s of [-1, 1]) {
      box(5.2, 1.08, .06, mat.red, -.1, .92, s * 1.12, g);
      board(g, TEX.pso, 2.8, .7, V(-.1, 1.6, s * 1.13), s > 0 ? 0 : Math.PI);
      board(g, TEX.flam, .3, .3, V(-.1, 1.08, s * 1.13), s > 0 ? 0 : Math.PI);
    }
    box(.06, 1.08, 2.3, mat.red, -2.7, .92, 0, g);
    box(1.7, 1.9, 2.3, mat.red, 3.45, .55, 0, g);
    box(1.72, .22, 2.32, mat.white, 3.45, 1.15, 0, g);
    box(.06, .7, 2.0, mat.dark, 4.31, 1.6, 0, g);
    const wg = new THREE.CylinderGeometry(.45, .45, .35, 16); wg.rotateX(Math.PI / 2);
    for (const x of [-1.9, -.9, 3.5]) for (const z of [-1.0, 1.0]) { const w = new THREE.Mesh(wg, mat.dark); w.position.set(x, .45, z); w.castShadow = true; g.add(w); }
    const load = new THREE.InstancedMesh(cylGeo, mat.cyl, 24); load.castShadow = true;
    const parts = [load, new THREE.InstancedMesh(valveGeo, mat.brass, 24), ...(out ? [new THREE.InstancedMesh(ringGeo, mat.red, 24)] : [])];   // valves on both; red neck rings on the finished load
    const m4 = new THREE.Matrix4();
    for (let i = 0; i < 24; i++) { m4.makeTranslation(-2.35 + (i % 8) * .62, .92, -.7 + Math.floor(i / 8) * .7); parts.forEach(p => p.setMatrixAt(i, m4)); load.setColorAt(i, C_OLD); }
    g.add(...parts);
    return {g, load, parts};
  }

  class Truck {
    constructor(site, dir) {
      Object.assign(this, makeTruck(dir === 'out'));
      this.site = site; this.dir = dir; this.out = dir === 'out';
      this.paths = TRUCK_PATHS[dir];
      this.plate = `${site.plate} ${8000 + Math.floor(R(100, 1999))} ${String.fromCharCode(65 + Math.floor(R(0, 26)))}${String.fromCharCode(65 + Math.floor(R(0, 26)))}`;
      this.spbe = `SPBE ${site.area.split(',')[0].replace(/^(Kab\.|Kota) /, '')} 0${1 + Math.floor(R(0, 4))}`;
      this.st = 'dock'; this.t = 0; this.timer = 0;
      this.n = this.out ? 9 : 14;
      this.g.userData.truck = this;
      if (this.out) for (let i = 0; i < 24; i++) this.load.setColorAt(i, C_NEW);
      site.group.add(this.g);
    }
    get status() { return {arrive: 'Menuju dok', dock: this.out ? 'Memuat' : 'Bongkar', leave: this.out ? 'Berangkat ke SPBE' : 'Kembali ke SPBE', away: 'Di SPBE'}[this.st]; }
    update(dt) {
      const busy = this.site.trucks.some(o => o !== this && (o.st === 'arrive' || o.st === 'leave'));   // one truck on the apron at a time
      if (this.st === 'arrive') { this.t += dt / 6; if (this.t >= 1) this.st = 'dock'; }
      else if (this.st === 'leave') { this.t += dt / 6; if (this.t >= 1) { this.st = 'away'; this.timer = this.out ? R(.5, 1.5) : R(1, 3); } }
      else if (this.st === 'away') { this.timer -= dt; if (this.timer <= 0 && !busy) { this.st = 'arrive'; this.t = 0; this.n = this.out ? 0 : 24; this.snap = true; } }
      else if (this.st === 'dock' && (this.out ? this.n >= 24 : this.n <= 0) && !busy) { this.st = 'leave'; this.t = 0; }
      const [pa, pl] = this.paths, k = Math.min(1, this.t);
      const [P, d] = this.st === 'arrive' ? [pa, pa.len * (1 - (1 - k) ** 3)] : this.st === 'dock' ? [pa, pa.len] : [pl, pl.len * k ** 3];
      P.at(d, this.g.position); const dir = P.dir(d), tgt = Math.atan2(-dir.z, dir.x) + (P.rev?.includes(P.seg(d)) ? Math.PI : 0);   // reversing into the dock
      const da = Math.atan2(Math.sin(tgt - this.g.rotation.y), Math.cos(tgt - this.g.rotation.y));     // steer round the corners instead of snapping
      this.g.rotation.y += this.st === 'dock' || this.snap ? da : da * Math.min(1, dt * 5); this.snap = false;
      this.g.visible = this.st !== 'away';
      this.parts.forEach(p => { p.count = this.n; });
    }
  }

  // ---------- a BPT ----------
  const MAX = 140;
  const dummy = new THREE.Object3D();
  class Site {
    constructor(def) {
      Object.assign(this, def);
      this.group = new THREE.Group(); scene.add(this.group);
      this.pick = []; this.stations = []; this.cradle = {};
      this.seq = 4200 + Math.floor(R(0, 800));
      this.pExp = R(.004, .009); this.pW = R(.008, .018);
      // today's numbers before the page opened, from ONE set of figures: base cylinders shipped, 27 more between PAS and the truck
      const b = this.base, sh = laneShares(), pass = b + 27;
      this.lanes = {OK: Math.round(pass * sh.OK)}; this.lanes.PLAT = pass - this.lanes.OK;
      this.lanes.AFKIR = Math.round(pass * this.pW / (1 - this.pW));
      const pasN = pass + this.lanes.AFKIR;
      this.hydroAfkir = Math.round(pasN * this.pExp / (1 - this.pExp));
      // 'Diproses hari ini' per station (the PAS is the sum of its lanes); upstream stations run a few ahead, and up to the hydro also saw its rejects.
      // Annealing takes only R4 tabung, about 3 % of the day (none of the simulated ones)
      const r4 = Math.round(pasN * .03);
      this.seedCount = ST.map((_, k) => k === K.anneal ? r4 : k === K.las ? this.lanes.PLAT : k > K.las ? b + (ST.length - k) * 3 : k === K.pas ? 0
        : pasN + (K.pas - k) * 3 + (k <= K.hydro ? this.hydroAfkir : 0));
      this.doneLive = 0; this.afkirLive = 0;
      this.count = ST.map(() => 0); this.hist = ST.map(() => []); this.recentAfkir = [];
      this.cyl = []; this.slots = new Array(MAX).fill(null); this.cage = CAGES.map(() => []); this.cageN = CAGES.map(() => 0);
      this.bench = {q: [], cur: null}; this.hookT = {}; this.sealT = 0;
      this.buildShell(); this.buildLine();
      this.trucks = [new Truck(this, 'in'), new Truck(this, 'out')];
      this.pick.push(...this.trucks.map(t => t.g));
      this.inst = new THREE.InstancedMesh(cylGeo, mat.cyl, MAX); this.inst.castShadow = true;
      this.inst.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
      for (let s = 0; s < MAX; s++) { this.inst.setMatrixAt(s, C_HIDE); this.inst.setColorAt(s, C_OLD); }
      // fixed bounds covering the whole building and the dock: the computed sphere would only wrap the first frame's cylinders and break picking
      this.inst.boundingSphere = new THREE.Sphere(V(-4, 1.5, 0), 48);
      this.group.add(this.inst); this.pick.push(this.inst);
      [this.valve, this.ring] = [[valveGeo, mat.brass], [ringGeo, mat.red]].map(([geo, m]) => {   // drawn with each cylinder's matrix, or hidden
        const im = new THREE.InstancedMesh(geo, m, MAX); im.instanceMatrix.setUsage(THREE.DynamicDrawUsage); im.boundingSphere = this.inst.boundingSphere;
        for (let s = 0; s < MAX; s++) im.setMatrixAt(s, C_HIDE);
        this.group.add(im); return im;
      });
      this.prefill();
      { const live = this.cyl.filter(c => c.s === 'move'); this.seedCount = this.seedCount.map((v, k) => k > K.las && k !== K.anneal ? b + live.filter(c => c.next > k).length : v); }
      this.rejectAt = this.seq + 10; this.rejectHydro = false;
    }
    wall(x0, y0, x1, y1, h, m = mat.wall) {
      const a = B(x0, y0, 0), b = B(x1, y1, 0), len = a.distanceTo(b), mid = a.clone().add(b).multiplyScalar(.5);
      return y0 === y1 ? box(len + .3, h, .3, m, mid.x, 0, mid.z, this.group) : box(.3, h, len + .3, m, mid.x, 0, mid.z, this.group);
    }
    floor(x0, y0, x1, y1, m) {
      const f = new THREE.Mesh(new THREE.PlaneGeometry(x1 - x0, y1 - y0), m); f.rotation.x = -Math.PI / 2;
      f.position.copy(B((x0 + x1) / 2, (y0 + y1) / 2, .006)); f.receiveShadow = true; this.group.add(f); return f;
    }
    buildShell() {
      const g = this.group, P0 = (x, y) => B(x, y, 0);
      const flat = (x0, y0, x1, y1, m, h = .012) => { const p = P0((x0 + x1) / 2, (y0 + y1) / 2), o = box(x1 - x0, h, y1 - y0, m, p.x, 0, p.z, g); o.castShadow = false; return o; };
      box(124, .02, 116, mat.pad, -6, -.16, 6, g).castShadow = false;
      box(7, .03, 72, mat.road, -34.5, -.16, 42, g).castShadow = false;            // west road (plan y -6..-78): trucks come up it and leave south
      box(14, .03, 9, mat.road, -24.5, -.16, 13.7, g).castShadow = false;          // dock apron outside Pintu Masuk
      const dash = new THREE.InstancedMesh(new THREE.BoxGeometry(.12, .02, 1.4), M('#ffffff'), 40); let n = 0;
      for (let z = 8.6; z < 78; z += 3.2) { dummy.position.set(-34.5, -.12, z); dummy.rotation.set(0, 0, 0); dummy.scale.set(1, 1, 1); dummy.updateMatrix(); dash.setMatrixAt(n++, dummy.matrix); }
      dash.count = n; g.add(dash);
      // the building, 35 x 50 m as drawn: workshop y -11.46..18.75 (the drawing's dashed line to the annealing partition), the corridor
      // (Pintu Masuk, Stamping, WC) y -16.1..-11.46, Kantor and Ruang Ganti at the front, the annealing room behind its partition at the back
      const slab = box(35.3, .16, 50.3, mat.slab, 0, -.16, 0, g); slab.castShadow = false; this.pick.push(slab);   // clicking the floor deselects
      this.floor(-17.5, -25, 4.9, -16.1, floors.kantor); this.floor(4.9, -25, 17.5, -16.1, floors.ganti); this.floor(13.9, -16.1, 17.5, -12.4, floors.ganti);
      this.floor(-11.6, 18.75, 17.5, 25, floors.anneal); this.floor(-17.5, 18.75, -11.6, 25, floors.komp);
      for (const w of [this.wall(-17.5, 25, 17.5, 25, 5), this.wall(17.5, -25, 17.5, 25, 5)]) {      // Pertamina green bands on the tall walls
        for (const [y, h] of [[0, .5], [4.85, .35]]) { const s = w.clone(); s.material = mat.green; s.scale.set(w.geometry.parameters.width > 1 ? 1 : 1.07, h / 5, w.geometry.parameters.depth > 1 ? 1 : 1.07); s.position.y = y + h / 2; g.add(s); }
      }
      this.wall(-17.5, -25, 17.5, -25, .9);                                                                       // front (Kantor, Ruang Ganti)
      // west wall: Pintu Masuk (the truck dock, y -16..-11.5) and the two evacuation doors (Masuk y -9.6..-7.8, Keluar y 5.6..7.4)
      this.wall(-17.5, -25, -17.5, -16.0, .9); this.wall(-17.5, -11.5, -17.5, -9.6, .9); this.wall(-17.5, -7.8, -17.5, 5.6, .9); this.wall(-17.5, 7.4, -17.5, 25, .9);
      this.wall(-11.6, 18.75, -10.4, 18.75, 1.2); this.wall(-8.8, 18.75, 17.5, 18.75, 1.2); this.wall(-11.6, 18.75, -11.6, 25, 1.2);   // annealing partition, door x -10.4..-8.8
      this.wall(-17.5, -16.1, 2.0, -16.1, 1.2); this.wall(3.4, -16.1, 9.6, -16.1, 1.2); this.wall(11.0, -16.1, 17.5, -16.1, 1.2);   // corridor | Kantor, Ruang Ganti (doors)
      this.wall(4.9, -25, 4.9, -16.1, 1.2);                                                                        // Kantor | Ruang Ganti
      this.wall(13.9, -16.1, 13.9, -14.6, 1.2); this.wall(13.9, -13.4, 13.9, -12.4, 1.2); this.wall(13.9, -12.4, 17.5, -12.4, 1.2);   // WC
      // the drawing's areas as yellow floor lines; the evacuation route in green along the west wall between its two doors
      const zone = (x0, y0, x1, y1, m = mat.zone) => { const t = .08; flat(x0, y0, x1, y0 + t, m); flat(x0, y1 - t, x1, y1, m); flat(x0, y0, x0 + t, y1, m); flat(x1 - t, y0, x1, y1, m); };
      for (const r of [[-10.03, 9.38, -1.77, 12.5], [6.88, -1.56, 11.21, 9.9], [-8.06, -.52, -5.31, 7.29], [-.98, -1.56, 1.77, 7.29], [-4.52, 3.13, -1.77, 5.73],
        [-11.6, -6.25, -8.45, 3.65], [-7.67, -7.81, -5.31, -2.08], [-4.13, -10.42, 3.34, -2.08], [4.52, -6.77, 6.88, -3.13], [8.46, -6.25, 11.21, -3.65],
        [5.31, -10.94, 16.72, -7.81], [3.74, -15.1, 7.28, -12.5]]) zone(...r);
      zone(-17.35, 3.65, -11.6, 9.38, mat.evak); zone(-17.35, -11.46, -11.6, -6.25, mat.evak); flat(-17.3, -6.25, -16.5, 3.65, mat.evak);
      { const dl = new THREE.InstancedMesh(new THREE.BoxGeometry(.7, .012, .1), mat.zone, 40); let m = 0;   // the dashed line: the workshop's front edge
        for (let x = -17.0; x < 17.3; x += 1.1) { dummy.position.copy(P0(x, -11.46)).setY(.006); dummy.rotation.set(0, 0, 0); dummy.scale.set(1, 1, 1); dummy.updateMatrix(); dl.setMatrixAt(m++, dummy.matrix); }
        dl.count = m; g.add(dl); }
      // door signs, both faces: the two green evacuation exits and Pintu Masuk
      for (const [y0, y1, bg, lines] of [[5.6, 7.4, '#1a9e4b', [['JALUR EVAKUASI', 60, 72], ['KELUAR', 84, 158]]], [-9.6, -7.8, '#1a9e4b', [['JALUR EVAKUASI', 60, 72], ['MASUK', 84, 158]]],
        [-16.0, -11.5, '#0455b5', [['PINTU MASUK', 96, 110]]]]) {
        const t = teks(512, 220, bg, '#ffffff', lines), y = (y0 + y1) / 2, w = Math.min(2.2, y1 - y0 + .2);
        for (const yy of [y - w / 2, y + w / 2]) { const p = P0(-17.5, yy); box(.08, 2.75, .08, mat.dark, p.x, 0, p.z, g); }
        for (const yaw of [Math.PI / 2, -Math.PI / 2]) board(g, t, w, w * 220 / 512, B(-17.5 + Math.sign(yaw) * .05, y, 2.75 - w * 110 / 512), yaw);
      }
      // Pertamina dressing: the BPT name board on the front facade (§4.3.14 p.38), the safety board outside Pintu Masuk (Lampiran 1.2
      // p.92), APAR at red triangle signs: 4 in the workshop, welding, annealing, office (§9.3 p.82), one 70 kg APAB
      for (const x of [-8.0, -3.9]) { const p = P0(x, -25.35); box(.14, 4.05, .14, mat.green, p.x, 0, p.z, g); }
      board(g, TEX.bpt, 4, 1.2, B(-5.95, -25.37, 3.4), 0, mat.green);
      { // the BPT's name banner on the tall back wall, as on Sumedang's twin: name, then the Pertamina and PERTA logos
        const cv = Object.assign(document.createElement('canvas'), {width: 2048, height: 256}), c = cv.getContext('2d');
        const t = Object.assign(new THREE.CanvasTexture(cv), {colorSpace: THREE.SRGBColorSpace, anisotropy: 4});
        const logos = ['pertamina-logo.png', 'perta-logo.png'].map(f => Object.assign(new Image(), {src: ASSET + f}));
        const draw = () => {
          c.fillStyle = '#ffffff'; c.fillRect(0, 0, 2048, 256);
          const gr = c.createLinearGradient(0, 0, 2048, 0); gr.addColorStop(0, '#e5262b'); gr.addColorStop(1, '#0455b5');
          c.fillStyle = gr; c.fillRect(0, 232, 2048, 24);
          let x = 1990;                                  // logos right-aligned: [Pertamina] [PERTA]
          for (const [im, h] of [[logos[1], 128], [logos[0], 92]]) {
            if (!im.complete || !im.naturalWidth) continue;
            const w = im.naturalWidth * h / im.naturalHeight; x -= w; c.drawImage(im, x, 116 - h / 2, w, h); x -= 56;
          }
          const nama = PLANT.name.toUpperCase();
          c.fillStyle = '#0455b5'; c.textBaseline = 'middle';
          let fs = 120; do c.font = `800 ${fs}px Inter, Arial`; while (c.measureText(nama).width > x - 110 && --fs > 50);
          c.fillText(nama, 64, 120); t.needsUpdate = true;
        };
        logos.forEach(im => im.onload = draw); draw();
        const s = new THREE.Mesh(new THREE.PlaneGeometry(17, 2.125), new THREE.MeshBasicMaterial({map: t}));
        s.position.copy(B(0, 24.83, 4.2)); g.add(s);
      }
      for (const y of [-20.58, -19.5, -18.42]) { const p = B(-18.72, y, -.14); box(.06, 2.45, .1, mat.frame, p.x, p.y, p.z, g); }   // feet of the safety board
      board(g, TEX.safety, 2.21, 1.82, B(-18.75, -19.5, 1.4), -Math.PI / 2);
      const apar = (x, y, yaw) => {                  // APAR DCP on the floor, its triangle sign on a post above it, facing into the room
        const p = P0(x, y), f = V(Math.sin(yaw), 0, Math.cos(yaw));
        cyl(.09, .55, mat.red, p.x, 0, p.z, g); cyl(.03, .08, mat.dark, p.x, .55, p.z, g);
        const q = p.clone().addScaledVector(f, -.14); box(.05, 2.2, .05, mat.dark, q.x, 0, q.z, g);
        board(g, TEX.apar, .35, .3, q.clone().addScaledVector(f, .03).setY(2.0), yaw, mat.white);
      };
      apar(-17.1, .5, Math.PI / 2); apar(17.1, -3.0, -Math.PI / 2); apar(-17.1, 15.0, Math.PI / 2); apar(1.0, 18.4, 0);   // workshop
      apar(17.1, -7.2, -Math.PI / 2); apar(17.1, 20.5, -Math.PI / 2); apar(-17.1, -20.0, Math.PI / 2);                    // welding, annealing, office
      { const p = P0(-14.5, 14.0);                                                            // APAB 70 kg on wheels
        cyl(.2, .85, mat.red, p.x, .18, p.z, g); box(.06, 1.1, .5, mat.dark, p.x - .26, .05, p.z, g);
        for (const dz of [-.3, .3]) { const w = new THREE.Mesh(new THREE.CylinderGeometry(.17, .17, .06, 14).rotateX(Math.PI / 2), mat.dark); w.position.set(p.x - .12, .17, p.z + dz); g.add(w); } }
      // kompresor in the back corner west of the annealing room
      const tank = new THREE.Mesh(new THREE.CylinderGeometry(.55, .55, 2.6, 18).rotateZ(Math.PI / 2), mat.tank);
      tank.position.copy(B(-14.6, 21.6, .85)); tank.castShadow = true; g.add(tank);
      for (const x of [-15.5, -13.7]) { const p = B(x, 21.6, 0); box(.12, .35, .7, mat.dark, p.x, 0, p.z, g); }
      { const u = P0(-12.7, 23.6); box(1.1, 1.0, .9, mat.blue2, u.x, 0, u.z, g); box(.9, .12, .7, mat.dark, u.x, 1.0, u.z, g);
        const pp = P0(-13.4, 22.7); box(1.4, .08, .08, mat.steel, pp.x, 1.25, pp.z, g); }
      // ruang ganti: lockers on the east wall, helmet shelf on the front wall, a bench; shared with the seal tape station (its two
      // machines against the Kantor wall, as drawn)
      for (let i = 0; i < 13; i++) { const p = P0(17.0, -16.8 - i * .58); box(.5, 1.9, .55, i % 2 ? mat.locker : mat.locker2, p.x, 0, p.z, g); }
      { const p = P0(12.4, -24.65); box(1.6, .05, .3, mat.steel, p.x, 1.3, p.z, g);
        for (let i = 0; i < 3; i++) { const h = new THREE.Mesh(new THREE.SphereGeometry(.15, 10, 6, 0, Math.PI * 2, 0, Math.PI / 2), mat.orange); h.position.copy(P0(11.85 + i * .45, -24.65)).setY(1.35); g.add(h); } }
      { const p = P0(11.6, -20.8); box(.4, .45, 2.4, mat.bench, p.x, 0, p.z, g); }
      // kantor: desks with a screen and a chair, a meeting table
      for (const x of [-14.5, -10.5, -6.5, -2.5]) for (const y of [-19.0, -22.4]) {
        const p = P0(x, y); box(1.4, .75, .7, mat.white, p.x, 0, p.z, g); box(.5, .32, .04, mat.screen, p.x, .75, p.z - .2, g); box(.45, .45, .45, mat.locker, p.x, 0, p.z + .65, g);
      }
      { const p = P0(1.6, -21.0); box(2.6, .75, 1.1, mat.bench, p.x, 0, p.z, g); }
      // WC: two toilets behind a partition, a sink counter
      for (const x of [15.0, 16.6]) { const p = P0(x, -15.5); box(.45, .42, .6, mat.white, p.x, 0, p.z, g); }
      { const p = P0(15.8, -15.0); box(.06, 1.2, 1.6, mat.wall, p.x, 0, p.z, g); }
      { const p = P0(15.7, -12.8); box(1.6, .85, .5, mat.white, p.x, 0, p.z, g); }
      for (let t = 0; t < 70; t++) {
        const x = R(-62, 62), z = R(-58, 58);
        if (x > -21 && x < 21 && z > -29 && z < 29) continue;                    // the building
        if (x > -42 && x < -15 && z > 2) continue;                                // dock apron and the west road
        trees.push([x, z, R(.7, 1.25)]);
      }
    }
    buildLine() {
      const g = this.group, bag = {};
      const put = (key, pos, yaw, sx, sy, sz) => { dummy.position.copy(pos); dummy.rotation.set(0, yaw, 0); dummy.scale.set(sx, sy, sz); dummy.updateMatrix(); (bag[key] ||= []).push(dummy.matrix.clone()); };
      const piece = (a, b, chain, e0, e1) => {           // one straight conveyor run, squared off at the corners
        const dir = b.clone().sub(a), L0 = dir.length(); dir.normalize();
        const A = a.clone().addScaledVector(dir, -e0), L = L0 + e0 + e1, mid = A.clone().addScaledVector(dir, L / 2);
        const yaw = Math.atan2(dir.x, dir.z), side = V(dir.z, 0, -dir.x), rail = chain ? 'railY' : 'railG';
        // over a bak test the bed and rails bridge the tank up to the lift cradle (gap ±CRADLE); no legs inside the pit
        const mids = [...DIP].flatMap(k => { const q = STPOS[k].clone().setY(A.y).sub(A), s = q.dot(dir); return q.addScaledVector(dir, -s).length() < .1 && s > 0 && s < L ? [s] : []; });
        const near = (s, r) => mids.some(m => Math.abs(s - m) < r), cuts = mids.map(m => [m - CRADLE, m + CRADLE]);
        let runs = [[0, L]];
        for (const [c0, c1] of cuts) runs = runs.flatMap(([r0, r1]) => [[r0, Math.min(r1, c0)], [Math.max(r0, c1), r1]].filter(([u, v]) => v > u));
        for (const [r0, r1] of runs) {
          const m = A.clone().addScaledVector(dir, (r0 + r1) / 2), l = r1 - r0;
          if (chain) put('bed', m.clone().setY(BELT - .03), yaw, W, .06, l);       // bed top = cylinder base
          for (const sg of [-1, 1]) put(rail, m.clone().addScaledVector(side, sg * (W / 2 + .03)).setY(BELT - .01), yaw, .05, .1, l);
        }
        if (!chain) for (let s = .08; s < L; s += .15) if (!near(s, CRADLE)) put('roller', A.clone().addScaledVector(dir, s).setY(BELT - .03), yaw, W - .04, .028, .028);
        for (const sg of [-1, 1]) for (let s = .2; s < L; s += 1.4) if (!near(s, TANK + .2)) put(rail, A.clone().addScaledVector(dir, s).addScaledVector(side, sg * W / 2).setY((BELT - .06) / 2), yaw, .05, BELT - .06, .05);
      };
      for (const P of Object.values(PATHS)) {
        const last = P.p.length - 1;
        if (P.hang) {                                    // overhead chain: rail at 2.98, posts beside it
          for (let i = 1; i <= last; i++) {
            const a = P.p[i - 1], b = P.p[i], L = a.distanceTo(b), dir = b.clone().sub(a).normalize(), yaw = Math.atan2(dir.x, dir.z), side = V(dir.z, 0, -dir.x);
            put('ohrail', a.clone().add(b).multiplyScalar(.5).setY(2.98), yaw, .08, .08, L + .1);
            for (let s = 0; s <= L; s += 3.2) {
              if ((s < .5 && i > 1) || L - s < .5) continue;                     // no post at a corner, where the hanging cylinders swing past
              const p = a.clone().addScaledVector(dir, s), q = p.clone().addScaledVector(side, .55);
              if (postBlocked(q)) continue;                                       // never on a floor run: hung from the roof there
              put('ohpost', q.setY(1.55), yaw, .07, 3.1, .07);
              put('ohpost', p.clone().addScaledVector(side, .28).setY(3.07), yaw, .55, .05, .05);
            }
          }
          continue;
        }
        for (let i = 1; i <= last; i++) piece(P.p[i - 1], P.p[i], P.chain.includes(i),
          i === 1 && P.trim0 ? -(W / 2 + .04) : W / 2, i === last && P.trim1 ? -(W / 2 + .04) : W / 2);
      }
      for (const [key, list] of Object.entries(bag)) {
        const im = new THREE.InstancedMesh(PARTS[key][0], PARTS[key][1], list.length);
        list.forEach((m, i) => im.setMatrixAt(i, m)); im.castShadow = key !== 'roller'; im.receiveShadow = true; g.add(im);
      }
      ST.forEach((s, k) => this.stations.push(s.gone ? null : this.buildStation(k)));
      for (const c of CAGES) { // the afkir cages
        const f = new THREE.Mesh(new THREE.PlaneGeometry(1.9, 1.9), mat.redT); f.rotation.x = -Math.PI / 2; f.position.set(c.x, .012, c.z); g.add(f);
        const e = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(1.9, 1.3, 1.9)), new THREE.LineBasicMaterial({color: '#e5262b'}));
        e.position.set(c.x, .65, c.z); g.add(e);
        for (const [dx, dz] of [[-.95, -.95], [.95, -.95], [-.95, .95], [.95, .95]]) box(.07, 1.3, .07, mat.red, c.x + dx, 0, c.z + dz, g);
      }
      this.sparks = GD.tables.map(t => { const s = new THREE.Mesh(new THREE.SphereGeometry(.09, 8, 6), mat.spark); s.position.copy(t).add(V(.25, .55, 0)); s.visible = false; g.add(s); return s; });
      this.gd = {antre: [], tables: [null, null], siap: []};
      const troli = () => {                                                           // operator pushing a cart (cart in front, local +x)
        const fig = new THREE.Group(); person(fig, 0, 0);
        box(1.45, .06, .95, mat.steel, 1.07, .2, 0, fig); box(.05, .85, .9, mat.dark, .35, .2, 0, fig);
        for (const [x, z] of [[.5, -.42], [.5, .42], [1.65, -.42], [1.65, .42]]) { const w = new THREE.Mesh(new THREE.CylinderGeometry(.09, .09, .06, 10).rotateX(Math.PI / 2), mat.dark); w.position.set(x, .09, z); fig.add(w); }
        g.add(fig); return fig;
      };
      this.porter = {st: 'plat', t: 0, tick: 0, load: [], walk: null, d: 0, next: null, yaw: PARK.plat, pos: B(10.0, -11.25, 0), fig: troli()};
    }
    buildStation(k) {
      const g = new THREE.Group(), s = ST[k], dir = STDIR[k], [sx, sy] = STXY[k];
      g.position.copy(STPOS[k]); g.rotation.y = Math.atan2(dir.x, dir.z);
      const local = (x, y) => B(x, y, 0).sub(STPOS[k]).applyAxisAngle(V(0, 1, 0), -g.rotation.y);   // plan point -> this station's frame
      const swap = Math.abs(Math.sin(g.rotation.y)) > .5;
      const P = (x, y, w, h, d, m, yb = 0) => { const p = local(x, y); return box(swap ? d : w, h, swap ? w : d, m, p.x, yb, p.z, g); };   // box at plan (x, y): w along plan x, d along plan y
      const rect = (x0, y0, x1, y1, h, m, yb = 0) => P((x0 + x1) / 2, (y0 + y1) / 2, Math.abs(x1 - x0), h, Math.abs(y1 - y0), m, yb);
      const PC = (x, y, r, h, m, yb = 0) => { const p = local(x, y); return cyl(r, h, m, p.x, yb, p.z, g); };
      const man = (x, y, face) => { const p = local(x, y), m = person(g, p.x, p.z); if (face !== undefined) m.rotation.y = face - g.rotation.y; return m; };   // face: plan heading (0 east, π/2 north)
      const ring = (r0, r1, color, op) => {
        const m = new THREE.Mesh(new THREE.RingGeometry(r0, r1, 48), new THREE.MeshBasicMaterial({color, transparent: !!op, opacity: op || 1, ...HOLE}));
        m.rotation.x = -Math.PI / 2; m.position.y = .014; g.add(m);
      };
      const col = s.auto ? COL.auto : COL.manual, r = s.ring;
      if (r >= 2) ring(r - .1, r + .1, col);                                          // a room: outline only
      else if (r) { ring(r, r * 1.15, col); const d = new THREE.Mesh(new THREE.CircleGeometry(r, 40), new THREE.MeshBasicMaterial({color: col, transparent: true, opacity: .14, ...HOLE})); d.rotation.x = -Math.PI / 2; d.position.y = .01; g.add(d); }
      if (s.cam) ring(r * 1.2, r * 1.27, COL.cam);
      const frame = (len) => {                       // the reel's yellow-green inline test frame over the chain line
        for (const z of [-len / 2, 0, len / 2]) for (const x of [-.42, .42]) box(.09, 2.05, .09, mat.yg, x, 0, z, g);
        for (const x of [-.42, .42]) box(.1, .1, len + .1, mat.yg, x, 1.95, 0, g);
        for (let i = 0; i <= 4; i++) box(.84, .05, .05, mat.yg, 0, 1.98, -len / 2 + i * len / 4, g);
        for (let i = 0; i < 4; i++) { const z = -len / 2 + len * (i + .5) / 4; box(.08, .66, .08, mat.steel, 0, 1.29, z, g); box(.07, .04, .07, mat.brass, 0, 1.25, z, g); }
        box(.04, .22, len * .7, mat.yg, .45, 1.6, 0, g);
        for (let i = 0; i < 5; i++) box(.03, .09, .09, mat.white, .48, 1.66, -len * .3 + i * len * .15, g);
        box(.02, .32, .9, mat.white, -.45, 1.6, 0, g);
        box(.25, 1.5, .4, mat.white, .62, 0, -(len / 2 + .35), g);                    // control cabinet on the floor
        return 2.35;
      };
      const bak = n => {                             // bak test (§5.6): water tank sunk in a floor pit round the chain, lift cradle at the stop, n plunger heads, gauge board at 8 kg/cm²
        const X = .6, PIT = -.55, PX = X + .13, PZ = TANK + .13, FX = .85, FZ = TANK + .2;   // tank side walls ±X; pit opening ±PX × ±PZ (0.1 m round the tank); frame posts ±FX × ±FZ
        const mask = new THREE.Mesh(new THREE.PlaneGeometry(2 * PX, 2 * PZ), new THREE.MeshBasicMaterial({colorWrite: false, depthWrite: false, stencilWrite: true, stencilRef: 1, stencilZPass: THREE.ReplaceStencilOp}));
        mask.rotation.x = -Math.PI / 2; mask.position.y = .002; mask.renderOrder = -1; g.add(mask);                 // cuts the opening out of slab, pad and ground (HOLE)
        for (const sg of [-1, 1]) {
          box(.04, -PIT, 2 * PZ + .08, mat.pit, sg * (PX + .02), PIT, 0, g); box(2 * PX, -PIT, .04, mat.pit, 0, PIT, sg * (PZ + .02), g);   // pit walls
          box(.08, .03, 2 * PZ + .16, mat.meter, sg * (PX + .08), 0, 0, g); box(2 * PX, .03, .08, mat.meter, 0, 0, sg * (PZ + .08), g);       // yellow pit edge
          box(.06, RIM - PIT, 2 * TANK + .06, mat.tank, sg * X, PIT, 0, g); box(2 * X, RIM - PIT, .06, mat.tank, 0, PIT, sg * TANK, g);       // tank walls, solid up to the rim
        }
        box(2 * PX + .08, .04, 2 * PZ + .08, mat.pit, 0, PIT - .04, 0, g); box(2 * X, .06, 2 * TANK, mat.tank, 0, PIT, 0, g);   // pit floor, tank floor
        const w = new THREE.Mesh(new THREE.PlaneGeometry(2 * X - .06, 2 * TANK - .06), mat.water); w.rotation.x = -Math.PI / 2; w.position.y = WATER; g.add(w);
        for (const z of [-FZ, 0, FZ]) for (const x of [-FX, FX]) box(.09, 2.05, .09, mat.yg, x, 0, z, g);             // the middle pair are the cradle's guides
        for (const x of [-FX, FX]) box(.1, .1, 2 * FZ + .1, mat.yg, x, 1.95, 0, g);
        for (const z of [-FZ, 0, FZ]) box(2 * FX + .1, .05, .05, mat.yg, 0, 1.98, z, g);
        for (let i = 0; i < n; i++) { const z = (i - Math.floor(n / 2)) * .3; box(.08, .5, .08, mat.steel, 0, 1.45, z, g); box(.07, .04, .07, mat.brass, 0, 1.41, z, g); }   // one over the stop; clear of a valve riding in (1.355)
        box(.04, .5, .7, mat.white, FX + .14, 1.1, .6, g); box(.05, .06, .3, mat.red, FX + .16, 1.32, .6, g);   // gauge board, needle at 8
        const cr = this.cradle[k] = new THREE.Group(); g.add(cr);                       // lift cradle: plate level with the bed, side arms up to sleeves on the guides
        box(W, .04, 2 * CRADLE - .04, mat.steel, 0, BELT - .04, 0, cr);
        for (const sg of [-1, 1]) {
          box(.21, .04, .06, mat.steel, sg * .355, BELT - .04, 0, cr); box(.05, 1.05, .05, mat.steel, sg * .45, BELT - .04, 0, cr);
          box(.4, .05, .05, mat.steel, sg * .65, BELT + .96, 0, cr); box(.13, .22, .13, mat.dark, sg * FX, BELT + .87, 0, cr);
        }
        return 2.35;
      };
      const valveMachine = () => {                   // valve fitting machine (§5.8): column, arm, pneumatic head over the neck
        box(.16, 2.0, .16, mat.dkgreen, -.55, 0, 0, g); box(.62, .18, .18, mat.dkgreen, -.27, 1.85, 0, g);
        box(.3, .35, .3, mat.blue2, 0, 1.42, 0, g); box(.05, .45, .05, mat.steel, 0, .98, 0, g);
        return 2.4;
      };
      const stack = (x, y, ready) => {               // a pallet of 24 tabung in two layers (Area Tabung's stock)
        const p = local(x, y); box(2.0, .12, 1.5, mat.bench, p.x, 0, p.z, g);
        const ims = [new THREE.InstancedMesh(cylGeo, mat.cyl, 24), new THREE.InstancedMesh(valveGeo, mat.brass, 24), ...(ready ? [new THREE.InstancedMesh(ringGeo, mat.red, 24)] : [])], m4 = new THREE.Matrix4();
        for (let i = 0; i < 24; i++) { m4.makeTranslation(p.x - .675 + (i % 4) * .45, .12 + Math.floor(i / 12) * .8, p.z - .45 + Math.floor(i / 4) % 3 * .45); ims.forEach(im => im.setMatrixAt(i, m4)); ims[0].setColorAt(i, ready ? C_NEW : C_OLD); }
        ims[0].castShadow = true; g.add(...ims);
      };
      let top = 2.3;
      switch (s.key) {
        case 'bongkar':                              // Area Tabung (receiving and loading): stock in, stock ready to load, two operators with hand trolis (§7.2, §5.23)
          stack(-1.1, -4.4, false); stack(2.2, -3.6, true);
          for (const [x, y] of [[-1.3, -7.4], [1.5, -8.6]]) { man(x, y); P(x + .45, y, .45, .04, .3, mat.steel); P(x + .45, y + .14, .45, 1.15, .04, mat.dark); }
          top = 2.9; break;
        case 'seleksi':                              // serial number scanned, initial weigh on a plate in the chain (Tabel 4.2 #2)
          box(.62, .04, .62, mat.steel, 0, BELT - .04, 0, g);
          P(sx + .95, sy, .6, .76, .7, mat.steel); P(sx + .95, sy + .1, .3, .1, .26, mat.white, .76); P(sx + .95, sy - .16, .22, .12, .03, mat.screen, .8);
          P(sx + .52, sy + .12, .05, 1.3, .05, mat.dark); P(sx + .27, sy + .12, .5, .08, .08, mat.dark, 1.3);           // scanner post, head over the chain
          man(sx + 1.6, sy, Math.PI); top = 1.9; break;
        case 'evak': {                               // evacuation frame, manometer reads 0 (§7.4)
          top = frame(2.4);
          const m = new THREE.Mesh(new THREE.CylinderGeometry(.13, .13, .03, 20).rotateZ(Math.PI / 2), mat.white), p = local(sx - .52, sy);
          m.position.set(p.x, 1.45, p.z); g.add(m); break;
        }
        case 'leak': case 'leak2': top = bak(5); break;   // Leak Test I and II: 5 stations each (Jesse 2026-11-03)
        case 'valve': top = valveMachine(); break;   // at Leak Test I's exit; the valve goes to the Pembersih Seal Tape bench
        case 'bersih':                               // Pembersih Seal Tape (Jesse 2026-11-03): old tape brushed off the removed valves, then on to Test Valve
          P(sx, sy + .3, 1.4, .78, .6, mat.bench);
          P(sx - .4, sy + .3, .35, .3, .3, M('#2b2f38'), .78); PC(sx - .4, sy + .08, .1, .03, mat.steel, .95);       // wire-brush motor and wheel
          for (let i = 0; i < 5; i++) PC(sx + .12 + i * .1, sy + .35, .028, .08, mat.brass, .78);                     // valves waiting
          P(sx + .55, sy + .95, .35, .35, .3, mat.dark);                                                               // bin for the old tape
          man(sx, sy - .4, Math.PI / 2); top = 1.7; break;
        case 'vtest': {                              // valve tester (§5.9): water tub, 6 sockets at 12 kg/cm², VALVE TESTER plate, OK and AFKIR crates (§7.7)
          P(sx, sy + .3, 1.2, .78, .6, mat.steel); P(sx, sy + .3, .95, .16, .42, mat.tank, .78);
          const w = new THREE.Mesh(new THREE.PlaneGeometry(.9, .38), mat.water), p = local(sx, sy + .3); w.rotation.x = -Math.PI / 2; w.position.set(p.x, .95, p.z); g.add(w);
          for (let i = 0; i < 6; i++) PC(sx - .35 + i * .14, sy + .3, .025, .12, mat.brass, .82);
          P(sx, sy + .56, .5, .1, .02, mat.white, .96);                                    // VALVE TESTER plate
          P(sx + .52, sy + .5, .04, .45, .04, mat.dark, .78); P(sx + .52, sy + .47, .16, .16, .03, mat.white, 1.2);   // 12 kg/cm² gauge
          P(sx - .45, sy + 1.25, .4, .3, .35, mat.green); P(sx + .45, sy + 1.25, .4, .3, .35, mat.red);   // OK / AFKIR crates
          man(sx, sy - .4, Math.PI / 2); top = 1.7; break;
        }
        case 'press': box(.7, 1.7, .8, mat.dkgreen, .8, 0, 0, g); box(.5, .35, .55, mat.dkgreen, .42, 1.3, 0, g); box(.1, .45, .1, mat.steel, .12, .95, 0, g); top = 2.1; break;
        case 'hydro': {                              // hydrostatic tester (§5.10): 8 heads at 0.34 m, burettes, guard panel; operator behind it, ear plugs (§7.9)
          for (const y of [sy - 1.45, sy + 1.45]) for (const x of [sx - .45, sx + .45]) P(x, y, .1, 2.45, .1, mat.hydro);
          for (const x of [sx - .45, sx + .45]) for (const h of [1.5, 2.38]) P(x, sy, .1, .1, 3.0, mat.hydro, h);
          P(sx, sy, .1, .1, 3.0, mat.hydro, 1.95); for (const y of [sy - 1.45, sy + 1.45]) P(sx, y, .9, .1, .1, mat.hydro, 2.38);   // head beam over the line
          for (let i = 0; i < 8; i++) {
            const y = sy + (i - 4) * .34;                                                         // head 4 sits over the stop
            P(sx, y, .08, .66, .08, mat.steel, 1.29); P(sx, y, .07, .04, .07, mat.brass, 1.25);
            P(sx - .45, y, .05, .63, .05, mat.glass, 1.75); P(sx - .45, y, .07, .07, .07, mat.amber, 1.6);   // burette under the top rail, lamp on the lower rail
          }
          P(sx + .72, sy, .04, 1.9, 2.9, mat.guard); P(sx + .72, sy, .06, .06, 2.9, mat.meter, 1.9);       // guard panel between the heads and the operator
          man(sx + 1.25, sy, Math.PI);
          P(sx + 1.5, sy - .95, .5, .9, .45, mat.blue2); P(sx + 1.5, sy - .95, .4, .03, .3, mat.screen, .9);   // audit kit console
          P(sx + 1.15, sy - 1.65, .08, 2.4, .08, mat.dark); P(sx + 1.0, sy - 1.65, .36, .2, .2, mat.dark, 2.35);   // CAM 1 over the line
          { const led = new THREE.Mesh(new THREE.SphereGeometry(.05, 8, 6), mat.camLed), p = local(sx + .82, sy - 1.65); led.position.set(p.x, 2.48, p.z); g.add(led); }
          top = 2.75; break;
        }
        case 'blast': {                              // hanger shot blast (§5.2): the overhead chain runs south through the cabinet; neck rings capped and hung at line A's end (§7.10)
          const X = sx + .6;                                                                      // cabinet centre: the chain passes through its west part
          P(X, sy, 2.6, 3.7, 2.8, mat.dkgreen); P(X + .3, sy, 1.6, .8, 1.6, mat.dkgreen, 3.7);
          for (const y of [sy + 1.42, sy - 1.42]) P(sx, y, .7, 1.1, .04, mat.dark, 1.95);       // chain openings, in at the north face, out at the south
          PC(X + 2.0, sy + .6, .45, 3.4, M('#7f8784', {metalness: .4})); P(X + 1.6, sy + .6, .5, .3, .3, mat.steel, 2.8);   // dust collector and duct
          P(X + 1.6, sy - 1.9, .5, 1.2, .3, mat.white); P(X + 1.6, sy - 2.06, .24, .3, .02, mat.screen, .85);       // control panel
          man(-10.0, -6.6, Math.PI);                                                              // at the hook: caps the neck rings, hangs the tabung on the chain
          top = 4.4; break;
        }
        case 'ut': man(sx + .75, sy, Math.PI); P(sx + .42, sy, .12, .1, .18, mat.meter, .95); top = 1.7; break;   // ultrasonic gauge, 4 points on body and heads (§7.11)
        case 'dalam':                                // gooseneck torch / inspection camera over the line + monitor (§7.12, §5.15)
          man(sx + .75, sy, Math.PI); P(sx + .5, sy - .32, .05, 1.1, .05, mat.dark); P(sx + .5, sy - .32, .04, .22, .32, mat.screen, 1.1);
          P(sx + .42, sy + .22, .04, 1.3, .04, mat.dark); P(sx + .22, sy + .22, .4, .04, .04, mat.dark, 1.3); top = 1.7; break;
        case 'pas':                                  // PERTA PAS weighing + camera frame over the end of the run; outlets west (AFKIR), east (PLAT), south (OK)
          for (const [x, z] of [[-.66, -.6], [.66, -.6], [-.66, .6], [.66, .6]]) box(.22, 1.75, .22, mat.white, x, 0, z, g);
          box(1.62, .32, 1.44, mat.blue, 0, 1.75, 0, g); box(1.0, .05, .9, mat.blue2, 0, BELT - .1, 0, g);
          box(.3, .18, .18, mat.dark, 0, 2.07, .45, g);
          { const led = new THREE.Mesh(new THREE.SphereGeometry(.05, 8, 6), mat.camLed); led.position.set(.16, 2.2, .45); g.add(led); }
          box(.06, 1.35, .06, mat.dark, .95, 0, -.75, g); box(.6, .45, .06, mat.screen, .95, 1.35, -.75, g);
          top = 2.5; break;
        case 'las':                                  // meja las at Area Timbang's east end: pallet in, two weld tables, pallet out; cylinders come and go by troli
          for (const t of GD.tables) {
            const q = t.clone().sub(STPOS[k]), y = -t.z;
            box(1.0, .76, .7, mat.steel, q.x, 0, q.z, g); man(16.85, y, Math.PI);
            P(17.1, y + .45, .3, .45, .4, mat.blue2);
            PC(17.15, y - .42, .11, 1.3, M('#1f4f99'));
          }
          for (const ctr of [GD.antre, GD.siap]) { const q = ctr.clone().sub(STPOS[k]); box(2.0, .12, 1.5, mat.bench, q.x, 0, q.z, g); }
          top = 2.2; break;
        case 'stamp':                                // manual stamping (§5.13): anvil and punches on a bench beside the OK lane; +5 years (§7.15)
          P(sx - .8, sy, .5, .78, .8, mat.bench); P(sx - .8, sy, .14, .14, .22, mat.dark, .78);
          for (let i = 0; i < 4; i++) P(sx - .95, sy - .15 + i * .06, .02, .1, .02, mat.steel, .78);
          man(sx - 1.45, sy, 0); top = 1.8; break;
        case 'anneal': {                             // annealing room behind its partition (§2.1): seam weld, then the §5.5 roller-conveyor tunnel furnace 12 × 1,5 × 1,8 m; R4 only (§7.16)
          const shell = M('#aab3bf', {metalness: .35, roughness: .5}), glow = new THREE.MeshBasicMaterial({color: '#ff7a2a'}), bare = M('#9aa3ad');
          rect(sx - 6, sy - .75, sx + 6, sy + .75, 1.5, shell, .3);                                 // the tunnel, 0,3–1,8 m
          for (let x = sx - 5.6; x <= sx + 5.7; x += 1.4) for (const y of [sy - .68, sy + .68]) P(x, y, .1, .3, .1, mat.dark);   // legs
          for (const x of [sx - 6.02, sx + 6.02]) P(x, sy, .04, .5, 1.0, glow, .4);                  // the glowing mouths at the roller height
          for (const [x0, x1] of [[sx - 8.4, sx - 6], [sx + 6, sx + 8.4]]) {                       // roller tables in and out
            for (let x = x0 + .1; x < x1; x += .2) P(x, sy, .05, .05, .7, mat.steel, BELT - .06);
            for (const y of [sy - .38, sy + .38]) rect(x0, y - .03, x1, y + .03, .08, mat.dark, BELT - .1);
            for (const x of [x0 + .2, x1 - .2]) for (const y of [sy - .35, sy + .35]) P(x, y, .06, BELT - .1, .06, mat.dark);
          }
          for (const x of [sx - 7.5, sx - 6.8, sx + 7.2]) { const c = new THREE.Mesh(cylGeo, bare), p = local(x, sy); c.position.set(p.x, BELT, p.z); c.castShadow = true; g.add(c); }   // R4 tabung, welded
          for (const x of [sx - 3, sx, sx + 3]) { P(x, sy + 1.05, .5, .6, .5, mat.blue2, .4); P(x, sy + .85, .12, .12, .3, mat.brass, .7); }   // LPG burners on the north side
          P(sx, sy + 1.45, 9.0, .08, .08, mat.brass, 1.0);                                           // gas line
          PC(sx + 4.5, sy + .3, .22, 2.2, mat.steel, 1.8);                                           // flue
          board(g, TEX.panas, 1.2, .6, local(sx, sy - .77).setY(1.05), 0);                          // the furnace display, ~640 °C
          P(sx + 6.9, sy - 1.3, .6, 1.6, .4, mat.white); board(g, TEX.panas, .44, .22, local(sx + 6.9, sy - 1.51).setY(1.3), 0);   // control cabinet
          P(sx - 10.0, sy - .2, 1.2, .76, .7, mat.steel); P(sx - 10.9, sy + .6, .5, .6, .5, mat.blue2); PC(sx - 11.0, sy - .2, .11, 1.3, M('#1f4f99'));   // seam weld table, welder, gas bottle
          man(sx - 10.0, sy - .95, Math.PI / 2);
          P(sx - 12.9, sy + 1.5, 2.0, .12, 1.5, mat.bench); P(sx + 9.7, sy, 2.0, .12, 1.5, mat.bench);   // pallets: received R4, annealed
          for (let i = 0; i < 3; i++) PC(sx + 11.0 + i * .5, sy + 2.4, .19, 1.3, mat.tank);          // fuel: LPG 50 kg (area bahan bakar)
          top = 2.4; break;
        }
        case 'cat': {                                // the drawing's L-shaped Stasiun Cat: the chain comes up the east arm (spray booth, tirai air on its east wall, §5.3) and turns west through the north arm (drying)
          const bw = mat.booth;
          rect(16.2, 0, 16.3, 17.2, 3.0, bw); rect(1.8, 17.1, 16.3, 17.2, 3.0, bw);                           // outer walls
          for (const r of [[11.55, 0, 11.65, 11.5], [1.8, 11.45, 11.65, 11.55]]) { rect(...r, .9, bw); rect(...r, .12, bw, 3.3); }   // inner walls: low, with a top band
          rect(11.6, -.05, 12.9, .05, 3.0, bw); rect(13.9, -.05, 16.3, .05, 3.0, bw); rect(12.9, -.05, 13.9, .05, .3, bw, 3.0);   // south end: the chain comes in at x 13.4
          rect(1.75, 11.5, 1.85, 13.8, 3.0, bw); rect(1.75, 14.8, 1.85, 17.2, 3.0, bw); rect(1.75, 13.8, 1.85, 14.8, .3, bw, 3.0);   // west end: it leaves at y 14.3
          rect(15.85, 2.0, 15.95, 10.0, 2.2, mat.water, .5);                                                   // tirai air: water sheet down the east wall
          rect(15.6, 2.0, 16.15, 10.0, .5, mat.tank); rect(15.65, 2.05, 16.1, 9.95, .02, mat.water, .46);   // trough it runs into
          for (const r of [[11.6, 0, 16.3, 17.2], [1.8, 11.5, 11.6, 17.2]]) rect(...r, .05, mat.canopy, 3.35).castShadow = false;
          man(12.4, sy, 0); P(12.75, sy, .3, .08, .08, mat.dark, 1.0);                                       // sprayer, gun toward the water wall
          man(6.9, -14.9, 0);                                                                                 // hangs cylinders from the OK lane on the chain
          for (let y = 2.5; y <= 10; y += 3.6) PC(16.0, y, .18, .9, mat.steel, 3.35);                          // exhaust stacks
          for (const x of [14.4, 14.95, 15.5]) { PC(x, -1.2, .23, .72, mat.b3); PC(x, -1.2, .25, .06, mat.lid, .72); }   // B3 waste: red lidded bins (§9.1 p.78)
          top = 3.9; break;
        }
        case 'sablon':                               // screen-print table beside the run under the paint chain's drop (§7.17): logo, BPT initials, red neck ring
          P(sx - .95, sy, .6, .85, 1.0, mat.bench); P(sx - .95, sy, .5, .03, .8, mat.dark, .85);
          P(sx - .8, sy + .3, .3, .02, .2, mat.white, .88); PC(sx - 1.0, sy - .35, .09, .14, mat.red, .85);
          man(sx - 1.6, sy, 0); top = 1.8; break;
        case 'seal': {                               // seal tape on tapered valves (§7.18), in the ruang ganti: the drawing's 2 machines against its Kantor wall
          const cab = M('#2b2f38'), tape = M('#1f6fe0');
          for (const y of [-18.75, -22.95]) {
            P(5.45, y, .7, .78, 1.2, mat.steel);                                                    // bench
            P(5.4, y + .1, .5, .5, .6, cab, .78); P(5.67, y + .1, .03, .22, .3, mat.screen, 1.05);  // machine cabinet, touchscreen on the operator's side
            for (let i = 0; i < 3; i++) PC(5.6, y - .3 - i * .12, .07, .05, tape, .785);            // PTFE spools
            for (let i = 0; i < 4; i++) PC(5.3, y - .45 + i * .07, .028, .08, mat.brass, .78);       // valves from the Test Valve OK crate
            man(6.3, y, Math.PI);
          }
          top = 2.0; break;
        }
        case 'pasang':                               // valve fitting machine, torque readout 11 Nm (Tabel 4.2 #19); its valves come seal-taped (station 'seal')
          top = valveMachine(); box(.05, .22, .32, mat.screen, -.64, 1.55, 0, g); break;
        case 'akhir': {                              // inline scale with LCD (Tabel 4.2 #21) + coating thickness check by an operator beside the run (#22)
          box(.62, .04, .62, mat.steel, 0, BELT - .04, 0, g);
          box(.06, 1.15, .06, mat.dark, -.55, 0, 0, g); box(.08, .22, .34, mat.dark, -.55, 1.15, 0, g);
          const l = new THREE.Mesh(new THREE.SphereGeometry(.07, 10, 8), mat.okLamp); l.position.set(-.55, 1.48, 0); g.add(l);
          P(sx + 1.1, sy - .2, .35, .9, .35, mat.white); P(sx + 1.1, sy - .2, .12, .18, .06, mat.meter, .9); man(sx + 1.6, sy - .2, Math.PI);
          top = 1.9; break;
        }
      }
      const lamp = new THREE.Mesh(new THREE.SphereGeometry(.12, 12, 8), new THREE.MeshBasicMaterial({color: col})), lp = LAMP[s.key];
      if (lp) { const [x, y, h = 1.5] = lp; P(x, y, .05, h, .05, mat.dark); lamp.position.copy(local(x, y)).setY(h + .1); }
      else lamp.position.y = top - .35;                                               // hangs from the station's frame or sits on its machine
      if (!OFFLINE.includes(k) && s.key !== 'akhir') g.add(lamp);
      g.traverse(o => { o.userData.st = k; });
      this.group.add(g); this.pick.push(g);
      return {g, top: top + .3};
    }
    newCyl(forcePass) {
      const slot = this.slots.indexOf(null); if (slot < 0) return null;
      const n = ++this.seq;
      const c = {
        id: `${this.code}-${String(n).padStart(6, '0')}`, doc: `RTB-${String(4400000 + n * 7).slice(-7)}`,
        exp: forcePass ? R(.4, 6) : rng() < this.pExp ? R(10.2, 13) : R(.4, 7.5),
        w0: q2(forcePass ? R(W_LO, W_HI) : rng() < this.pW ? R(4640, 4749) : R(W_LO, W_HI)),
        year: 2008 + Math.floor(R(0, 14)), thick: Math.round(R(60, 80)), tp: Math.round(R(1950, 2280)), spbe: this.trucks?.[0].spbe ?? `SPBE ${this.code}`,
        s: 'move', route: this.route('A', 0), leg: 0, d: 0, si: 0, next: K.seleksi, wait: 0, log: [], pos: V(0, 0, 0), slot, spin: R(0, 6.28),
      };
      this.slots[slot] = c; this.cyl.push(c); return c;
    }
    free(c) { this.slots[c.slot] = null; [this.inst, this.valve, this.ring].forEach(m => m.setMatrixAt(c.slot, C_HIDE)); this.cyl.splice(this.cyl.indexOf(c), 1); }
    log(c, k, t = clock(), bump = true) {
      const h = hasil(c, k); c.log[k] = {t, h};
      this.hist[k].unshift({id: c.id, t, h}); this.hist[k].length = Math.min(this.hist[k].length, 5); if (bump) this.count[k]++;
    }
    passes(c, k) { const n = plates(c.w0); return k !== K.anneal && (k !== K.las || (n > 0 && n <= 4)); }   // stations that leave a log line for this cylinder (annealing: R4 only, never simulated)
    route(pn, d) { const nx = NEXT[pn]; return [{p: pn, from: d, to: PATHS[pn].len, end: END[pn]}, ...(nx ? [{p: nx, from: 0, to: PATHS[nx].len, end: END[nx]}] : [])]; }
    place(c, pn, d) { c.route = this.route(pn, d); c.leg = 0; c.d = d; c.si = firstStop(pn, d); c.next = this.nextStop(c); }
    nextStop(c) {                                  // the next numbered stop on the cylinder's route, else the station its route ends at
      for (let i = c.leg; i < c.route.length; i++) {
        const L = c.route[i], st = PATHS[L.p].stops.find((s, j) => typeof s.k === 'number' && (i > c.leg ? s.d >= L.from - 1e-6 : j >= c.si) && s.d <= L.to + 1e-6);
        if (st) return st.k;
      }
      const L = c.route[c.route.length - 1];
      return L.end === 'pickup' ? K.las : L.end === 'hook' ? PATHS[HOOK[L.p]].stops.find(s => typeof s.k === 'number').k : ST.length;
    }
    prefill() {
      // backfilled history: each cylinder's station times increase step by step, and the cylinders furthest along are created (and logged)
      // first, so every station's 'Catatan terakhir' lists newest first. These passes are already inside the seeded daily counts.
      const now = Date.now(), back = (c, upto) => {
        const ts = []; let t = now - R(5, 25) * 1000;
        for (let k = upto - 1; k >= 1; k--) { ts[k] = t; t -= 30000 * R(.8, 1.2); }
        for (let k = 1; k < upto; k++) if (this.passes(c, k)) this.log(c, k, clock(new Date(ts[k])), false);
      };
      for (let i = 0; i < 6; i++) {
        const c = this.newCyl(false);
        if (i % 2) { c.exp = R(10.2, 12.5); back(c, K.hydro + 1); } else { c.w0 = q2(R(4640, 4749)); back(c, K.pas + 1); }
        this.toCage(c);
      }
      for (const pn of ['F', 'C', 'OK', 'U', 'BL', 'A']) {
        const P = PATHS[pn], ds = [];
        for (let d = .6; d < P.len - .6; d += GAP * R(1.7, 3.2)) ds.push(d);
        for (const d of ds.reverse()) {
          const next = this.nextStop({route: this.route(pn, d), leg: 0, si: firstStop(pn, d)});
          const c = this.newCyl(pn !== 'A' || next > K.leak); this.place(c, pn, d);
          c.sablon = next > K.sablon; back(c, next); c.blasted = next > K.blast; c.painted = next > K.cat; c.welded = plates(c.w0) > 0 && next > K.las;
        }
      }
      this.hist.forEach(l => l.sort((a, b) => b.t.localeCompare(a.t)));   // per-cylinder times are random: order each list by time
      // the first reject shows within seconds: the cylinder about to enter the hydro station fails its expansion test
      const h = this.cyl.filter(c => c.s === 'move' && c.route[c.leg].p === 'A' && c.next <= K.hydro).sort((a, b) => b.d - a.d)[0];
      if (h) h.exp = R(10.2, 12.5);
    }
    toCage(c) {
      c.s = 'cage'; c.reason = afkirReason(c);
      this.recentAfkir.unshift(c); this.recentAfkir.length = Math.min(this.recentAfkir.length, 6);
      // ponytail: each cage shows its last 7 in fixed slots; the oldest is carted off (scrap) instead of a scrap-forklift run
      const j = c.exp > 10 ? 0 : 1, i = this.cageN[j]++ % CAGE_XY[j].length, old = this.cage[j][i];   // uji tekan rejects west, PAS rejects east
      if (old) { old.s = 'scrap'; this.free(old); }
      this.cage[j][i] = c; c.pos.copy(B(...CAGE_XY[j][i], 0));
    }
    clear(pn, d, self) { return !this.cyl.some(o => o !== self && o.s === 'move' && o.route[o.leg].p === pn && Math.abs(o.d - d) < GAP); }
    arrive(c, st) {
      if (typeof st.k !== 'number') { c.wait = .7; return; }           // lifted off a hook onto the floor run below
      const k = st.k, key = ST[k].key;
      if (key === 'pasang' && !c.log[K.seal]) { this.log(c, K.seal); this.sealT = 1.2; }   // its valve comes from the seal tape benches (ruang ganti)
      c.at = k; c.wait = ST[k].dwell; this.log(c, k);
      if (key === 'valve') this.bench.q.push(c);                          // its valve goes to the Pembersih Seal Tape and Test Valve benches (benchStep)
      else if (key === 'hydro' && c.exp > 10) {                           // failed: rides on to line A's end and down the short lane into the west cage
        this.hydroAfkir++; this.afkirLive++; c.rej = true;
        c.route = [{p: 'A', from: c.d, to: PATHS.A.len}, {p: 'afkirH', from: 0, to: PATHS.afkirH.len, end: 'cage'}]; c.leg = 0;
      }
      else if (key === 'blast') c.blasted = true;
      else if (key === 'pas') {                                           // PAS sorts by plates: OK -> stamping, PLAT -> troli to the meja las, AFKIR -> cage
        const lane = laneOf(c.w0), pn = {OK: 'OK', PLAT: 'PLAT', AFKIR: 'afkirP'}[lane]; this.lanes[lane]++;
        if (lane === 'AFKIR') this.afkirLive++;
        c.route = [{p: 'U', from: c.d, to: PATHS.U.len}, {p: pn, from: 0, to: PATHS[pn].len, end: END[pn]}]; c.leg = 0;
      } else if (key === 'cat') c.painted = true;
      else if (key === 'sablon') c.sablon = true;
      c.next = this.nextStop(c);
    }
    legEnd(c) {
      const leg = c.route[c.leg], nx = c.route[c.leg + 1];
      if (leg.end === 'pickup' || leg.end === 'hook') return;             // waits at the lane end for the troli / a worker with the chain
      // a lane only takes the next cylinder when its start is empty, so nothing ever waits inside the PAS on top of another
      if (nx) { if (this.clear(nx.p, nx.from, c)) { c.leg++; c.d = nx.from; c.si = firstStop(nx.p, nx.from); } return; }
      if (leg.end === 'truck') {
        const t = this.trucks[1];
        if (t.st === 'dock' && t.n < 24 && !this.loading) {           // lifted onto its bed slot; counted when it lands (see step)
          c.s = 'load'; this.loading = c; const m = new THREE.Matrix4(); t.load.getMatrixAt(t.n, m);
          c.pos.setFromMatrixPosition(m).applyMatrix4(t.g.matrixWorld);
        }
      } else if (leg.end === 'cage') this.toCage(c);
    }
    step(dt) {
      this.trucks.forEach(t => t.update(dt));
      const tin = this.trucks[0];
      this.intakeT = (this.intakeT || 0) - dt;
      if (tin.st === 'dock' && tin.n > 0 && !ST[K.bongkar].down && this.intakeT <= 0 && this.clear('A', 0) && this.clear('A', GAP * .5)) {
        const c = this.newCyl(false);
        if (c) {
          tin.n--; this.intakeT = 1.7 / this.speed; c.spbe = tin.spbe; c.si = firstStop('A', 0); this.log(c, K.bongkar);
          const m = new THREE.Matrix4(); tin.load.getMatrixAt(tin.n, m); c.rp = V(0, 0, 0).setFromMatrixPosition(m).applyMatrix4(tin.g.matrixWorld); c.rf = c.pf = 0;
          // demo cadence: one sure reject every 20 intakes (about 75 s), alternating PAS and hydro, so a pitch always sees the afkir lanes work
          if (this.seq >= this.rejectAt) { if (this.rejectHydro) c.exp = R(10.2, 13); else c.w0 = q2(R(4640, 4749)); this.rejectHydro = !this.rejectHydro; this.rejectAt = this.seq + 20; }
        }
      }
      const v = BELT_V * this.speed * dt, byPath = {};
      for (const c of this.cyl) if (c.s === 'move') (byPath[c.route[c.leg].p] ||= []).push(c);
      for (const [pn, arr] of Object.entries(byPath)) {
        const P = PATHS[pn]; arr.sort((a, b) => b.d - a.d);
        for (let i = 0; i < arr.length; i++) {
          const c = arr[i], ahead = arr[i - 1];
          if (c.route[c.leg].p !== pn) continue;          // switched path earlier this frame
          if (c.wait > 0) {
            const sk = P.stops[c.si - 1]?.k;
            if (typeof sk === 'number' && ST[sk].down) continue;           // stopped station (AutoERP status): it keeps the cylinder
            c.wait -= dt * this.speed; if (c.wait <= 0 && c.after) { const f = c.after; c.after = null; f(); } continue;
          }
          const leg = c.route[c.leg], st = P.stops[c.si];
          const nd = Math.min(c.d + v, leg.to, ahead && ahead.route[ahead.leg].p === pn ? ahead.d - GAP : Infinity);
          if (st && st.d <= leg.to + 1e-6 && nd >= st.d) { c.d = Math.max(c.d, st.d); c.si++; this.arrive(c, st); continue; }
          c.blocked = nd - c.d < v * .5;                                 // held up behind another cylinder (counts as antre)
          c.d = Math.max(c.d, nd);
          if (c.d >= leg.to - 1e-6) this.legEnd(c);
        }
      }
      this.porterStep(dt); this.gudangStep(dt); this.benchStep(dt); this.sealT -= dt * this.speed;
      // a worker hangs the front cylinder of a lane on its chain whenever there is a gap: line A's end on the sandblast chain, the OK lane on the paint chain
      for (const [lane, chain] of Object.entries(HOOK)) {
        this.hookT[chain] = (this.hookT[chain] || 0) - dt * this.speed;
        if (this.hookT[chain] > 0 || !this.clear(chain, 0)) continue;
        const c = this.cyl.find(c => c.s === 'move' && c.route[c.leg].p === lane && c.route[c.leg].end === 'hook' && c.d >= PATHS[lane].len - 1e-3);
        if (c) { this.place(c, chain, 0); this.hookT[chain] = .3; }
      }
      for (const k of DIP) this.cradle[k].position.y = 0;
      for (const c of this.cyl) {
        let hang = false;
        if (c.s === 'move') {
          const pn = c.route[c.leg].p, P = PATHS[pn], at = c.wait > 0 && P.stops[c.si - 1]?.k;
          P.at(c.d, c.pos); hang = !!P.hang;
          const dip = DIP.has(at) ? dipOf(at, c.wait) : 0;
          c.pos.y = (hang ? HANG_Y : BELT) - dip; if (dip) this.cradle[at].position.y = -dip;
        }
        // hand-offs (lane -> troli -> pallet/table, hook on/off a chain, pallet re-slots) move c.pos in one step: the drawn position
        // eases over 0.4 s with a small lift (and turns over when it goes onto or off the hook)
        const flip = hang ? Math.PI : 0, key = c.s + (c.g || '') + (c.s === 'carry' ? '#' + this.porter.load.indexOf(c) : ''),
          moved = c.pp && c.pp.distanceToSquared(c.pos) > .04;
        if (!c.rp) { c.rp = c.pos.clone(); c.rf = c.pf = flip; }
        // a hand-off during a running one restarts from the drawn position and keeps its lift, so nothing jumps or stacks
        else if (key !== c.key || flip !== c.pf || (c.s !== 'carry' && moved)) c.tw = {p: c.rp.clone().setY(c.rp.y - (c.hop || 0)), f: c.rf, t: 0, h: c.hop || 0};
        c.key = key; c.pf = flip; (c.pp ||= c.pos.clone()).copy(c.pos);
        if (c.tw) {
          const k = c.tw.t = Math.min(1, c.tw.t + dt * this.speed / .4), e = k * k * (3 - 2 * k);
          c.rp.lerpVectors(c.tw.p, c.pos, e); c.hop = Math.max(Math.sin(Math.PI * k) * .3, c.tw.h * (1 - e)); c.rp.y += c.hop; c.rf = c.tw.f + (flip - c.tw.f) * e;
          if (k >= 1) c.tw = null;
        } else { c.rp.copy(c.pos); c.rf = flip; c.hop = 0; }
        dummy.position.copy(c.rp); dummy.rotation.set(c.rf, c.spin, 0); dummy.scale.set(1, 1, 1); dummy.updateMatrix();
        this.inst.setMatrixAt(c.slot, dummy.matrix);
        this.valve.setMatrixAt(c.slot, !c.log[K.valve] || c.log[K.pasang] ? dummy.matrix : C_HIDE);   // off at Pelepasan Valve, back on at Assy Valve
        this.ring.setMatrixAt(c.slot, c.sablon ? dummy.matrix : C_HIDE);
        this.inst.setColorAt(c.slot, c.rej || c.s === 'cage' || (c.s === 'move' && c.route[c.leg].p.startsWith('afkir')) ? C_AFKIR : c.painted ? C_NEW : c.blasted ? C_BARE : C_OLD);
      }
      this.inst.instanceMatrix.needsUpdate = this.valve.instanceMatrix.needsUpdate = this.ring.instanceMatrix.needsUpdate = true; this.inst.instanceColor.needsUpdate = true;
      if (this.loading && !this.loading.tw) {                             // landed on the keluar truck
        const c = this.loading; this.loading = null; this.trucks[1].n++; this.doneLive++; c.s = 'gone'; this.free(c);
      }
      this.sparks.forEach((s, i) => { s.visible = !!this.gd.tables[i]; if (s.visible) s.scale.setScalar(.6 + Math.random() * .9); });
    }
    // the troli operator walks his loop (turning on the spot before he walks off); porterAct() decides what to pick up / drop at each stop
    porterStep(dt) {
      const p = this.porter, sp = this.speed;
      let tgt = PARK[p.st];
      if (p.walk) { const dir = p.walk.dir(p.d); tgt = Math.atan2(-dir.z, dir.x) + (p.walk.rev?.includes(p.walk.seg(p.d)) ? Math.PI : 0); }
      const da = Math.atan2(Math.sin(tgt - p.yaw), Math.cos(tgt - p.yaw)), mx = PORTER.turn * dt * sp;
      p.yaw += Math.max(-mx, Math.min(mx, da)); p.yaw = Math.atan2(Math.sin(p.yaw), Math.cos(p.yaw));
      if (p.walk) {
        if (Math.abs(da) < .35) { p.d = Math.min(p.walk.len, p.d + PORTER.v * sp * dt); p.walk.at(p.d, p.pos); }
        if (p.d >= p.walk.len) { p.walk = null; p.st = p.next; p.t = 0; p.tick = 0; }
      } else {
        p.t += dt * sp; p.tick -= dt * sp;
        if (p.tick <= 0) { p.tick = PORTER.tick; this.porterAct(); }
      }
      p.fig.position.copy(p.pos); p.fig.rotation.y = p.yaw;
      p.load.forEach((c, i) => c.pos.copy(p.pos).add(V(.62 + ((i % 6) >> 1) * .45, 0, ((i & 1) - .5) * .46).applyAxisAngle(V(0, 1, 0), p.yaw)).setY(.26 + Math.floor(i / 6) * .8));
    }
    porterAct() {
      const p = this.porter, go = (w, next) => { p.walk = WALK[w]; p.d = 0; p.next = next; }, full = p.load.length >= PORTER.cap;
      if (p.st === 'plat') {                     // pick the front cylinder of the PLAT lane
        const ready = this.cyl.find(c => c.s === 'move' && c.route[c.leg].p === 'PLAT' && c.d >= PATHS.PLAT.len - 1e-3);
        if (ready && !full) { ready.s = 'carry'; p.load.push(ready); return; }
        if (full || (p.load.length && p.t > 2.5) || (!p.load.length && this.gd.siap.length && p.t > 1)) go('platToGudang', 'gudang');
      } else if (p.st === 'gudang') {            // drop the ones that need plates, take the welded ones
        const raw = p.load.find(c => !c.welded && plates(c.w0) > 0);
        if (raw) { p.load.splice(p.load.indexOf(raw), 1); raw.s = 'gudang'; raw.g = 'antre'; this.gd.antre.push(raw); return; }
        if (this.gd.siap.length && !full) { const c = this.gd.siap.shift(); c.s = 'carry'; p.load.push(c); return; }
        go('gudangToOk', 'ok');
      } else if (p.st === 'ok') {                // welded cylinders back onto the OK lane, ahead of stamping
        if (p.load.length) { if (this.clear('OK', OK_DROP)) { const c = p.load.shift(); c.s = 'move'; this.place(c, 'OK', OK_DROP); } return; }
        go('okToPlat', 'plat');
      }
    }
    gudangStep(dt) {
      const gd = this.gd;
      if (ST[K.las].down) return;                                         // las stopped (AutoERP status)
      gd.tables.forEach((c, i) => {
        if (!c && gd.antre.length) { c = gd.tables[i] = gd.antre.shift(); c.g = 'las'; c.weldT = Math.max(1.5, plates(c.w0) * ST[K.las].dwell); c.pos.copy(GD.tables[i]); }
        if (c && (c.weldT -= dt * this.speed) <= 0) { this.log(c, K.las); c.next = K.stamp; c.welded = true; c.g = 'siap'; gd.siap.push(c); gd.tables[i] = null; }
      });
      gd.antre.forEach((c, i) => grid(GD.antre, i, c.pos));
      gd.siap.forEach((c, i) => grid(GD.siap, i, c.pos));
    }
    benchStep(dt) {                               // Pembersih Seal Tape, then Test Valve: the valves taken off at Pelepasan Valve, one at a time; the cylinder rides on without its valve
      const b = this.bench;
      if (ST[K.vtest].down) return;
      if (ST[K.bersih].down) return;
      if (!b.cur && b.q.length) b.cur = {c: b.q.shift(), k: K.bersih, t: ST[K.bersih].dwell};
      if (b.cur && (b.cur.t -= dt * this.speed) <= 0) { this.log(b.cur.c, b.cur.k); b.cur = b.cur.k === K.bersih ? {c: b.cur.c, k: K.vtest, t: ST[K.vtest].dwell} : null; }
    }
    get done() { return this.base + this.doneLive; }
    get afkir() { return this.hydroAfkir + this.lanes.AFKIR; }        // hydro rejects + the PAS afkir lane
    get passRate() { return 100 * this.done / (this.done + this.afkir); }
    processed(k) { return k === K.pas ? Object.values(this.lanes).reduce((a, b) => a + b) : this.seedCount[k] + this.count[k]; }
    stationState(k) {
      const key = ST[k].key;
      if (key === 'bongkar') { const t = this.trucks[0], dock = t.st === 'dock'; return {busy: dock && t.n > 0, cur: null, queue: dock ? t.n : 0}; }
      if (key === 'bersih' || key === 'vtest') { const b = this.bench, on = b.cur?.k === k; return {busy: on, cur: on ? b.cur.c : null, queue: key === 'bersih' ? b.q.length : 0}; }
      if (key === 'seal') return {busy: this.sealT > 0, cur: null, queue: 0};
      if (key === 'las') {
        const t = this.gd.tables.filter(Boolean);
        return {busy: !!t.length, cur: t[0], queue: this.gd.antre.length + this.porter.load.filter(c => !c.welded && plates(c.w0) > 0).length + this.cyl.filter(c => c.s === 'move' && c.route[c.leg].p === 'PLAT').length};
      }
      const mv = this.cyl.filter(c => c.s === 'move'), line = lineOf(k);
      let cur = mv.find(c => c.wait > 0 && PATHS[c.route[c.leg].p].stops[c.si - 1]?.k === k), held = false;   // the stop it is actually standing at
      if (!cur && k === K.pas) { cur = mv.find(c => c.route[c.leg].p === 'U' && c.d >= PATHS.U.len - 1e-6); held = !!cur; }   // weighed, waiting for the sorter
      // queue: blocked cylinders on this station's own line
      return {busy: !!cur, held, cur, queue: mv.filter(c => c.next === k && !(c.wait > 0) && c.blocked && c.route[c.leg].p === line).length};
    }
  }
  const pathOf = c => c.s === 'move' ? c.route[c.leg].p : c.s;

  bpt = new Site(PLANT);
  { // all trees in two instanced meshes
    const crowns = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 0), mat.tree, trees.length);
    const trunks = new THREE.InstancedMesh(new THREE.CylinderGeometry(.12, .16, 1.2, 6), mat.trunk, trees.length);
    crowns.castShadow = trunks.castShadow = true;
    trees.forEach(([x, z, s], i) => {
      dummy.rotation.set(0, s * 7, 0); dummy.scale.set(s, s * 1.15, s); dummy.position.set(x, 1.1 + s * .9, z); dummy.updateMatrix(); crowns.setMatrixAt(i, dummy.matrix);
      const th = 1.26 + .9 * s; dummy.scale.set(1, th / 1.2, 1); dummy.position.set(x, th / 2 - .16, z); dummy.updateMatrix(); trunks.setMatrixAt(i, dummy.matrix);   // yard up into the crown
    });
    dummy.scale.set(1, 1, 1); scene.add(crowns, trunks);
  }

  // ---------- camera moves ----------
  const SITE_OFF = V(-49, 64, 71), INTRO_OFF = V(-90, 170, 200), CENTER = V(-3, 0, -8);   // centre biased left: in Desk the side panel is on the left
  let fly = null;
  const ease = t => t < .5 ? 4 * t * t * t : 1 - (-2 * t + 2) ** 3 / 2;
  function flyTo(target, off, dur = 1.8) {
    fly = {t: 0, dur, p0: camera.position.clone(), t0: controls.target.clone(), t1: target.clone(), p1: target.clone().add(off)};
    controls.enabled = false;
  }

  // ---------- pins (HTML over the canvas) ----------
  const pinsEl = byId('pins');
  let pins = [];
  function pin(html, cls, world, onPick) {
    const el = document.createElement('div'); el.className = 'pin ' + cls; el.innerHTML = `<div class="b">${html}</div>`;
    let pt = '';
    el.addEventListener('pointerdown', e => { pt = e.pointerType; });
    el.addEventListener('click', e => {             // touch has no hover: a tap opens this label and closes the others (mouse uses :hover)
      if ((e.pointerType || pt) !== 'mouse') { const open = !el.classList.contains('open'); pins.forEach(q => q.el.classList.remove('open')); el.classList.toggle('open', open); }
      onPick();
    });
    pinsEl.appendChild(el); const p = {el, world}; pins.push(p); return p;
  }
  function buildPins() {
    pinsEl.innerHTML = ''; pins = [];
    const s = bpt, at = v => () => v;
    ST.forEach((st, k) => {
      if (st.gone) return;
      const c = st.down ? st.down.col : st.auto ? COL.auto : COL.manual;
      st.pin = pin(`<span class="n" style="background:${c}">${k}</span><span class="t">${esc(st.n)}${st.down ? ' · ' + st.down.txt : ''}</span>`, '', at((PIN[k] ?? STPOS[k]).clone().setY(s.stations[k].top)), () => select({type: 'station', k}));
      st.pin.st = true;
    });
    const label = (icon, bg, text, p, msg, cls = '') => pin(`<span class="n" style="background:${bg}">${icon}</span><span class="t">${text}</span>`, cls, at(p), () => toast(msg));
    label('✕', '#ffd0d0', 'Afkir · uji tekan', CAGES[0].clone().setY(1.9), `Kandang afkir: tabung gagal ${ST[K.hydro].n} (pengembangan > 10 %) turun dari ujung lini A`);
    label('✕', '#ffd0d0', 'Afkir · timbang', CAGES[1].clone().setY(1.9), `Kandang afkir: tabung dari ${ST[K.pas].n} yang butuh > 4 plat`);
    label('⇶', '#dbe7fb', 'Sortir PAS · OK · PLAT · AFKIR', B(8.9, -7.9, 1.3), 'PAS memilah: OK → stamping; PLAT (1–4 plat) → troli ke meja las, lalu kembali ke jalur OK; AFKIR (> 4 plat) → kandang');
    label('⤒', COL.manual, 'Gantung · sandblast', B(-10.25, -7.5, 1.9), `Dari ${ST[K.hydro].n}, tabung digantung di konveyor gantung menuju ${ST[K.blast].n} (stasiun ${K.blast})`);
    label('⤓', COL.manual, 'Turun gantungan', B(7.65, 1.6, 1.9), `Tabung diturunkan dari konveyor gantung sandblast ke ${ST[K.ut].n} (stasiun ${K.ut})`);
    label('▦', '#e3e9f2', 'Area Tabung', B(-.4, -2.9, 1.7), `Area Tabung: tabung dari truk diterima di sini dan yang lolos disiapkan untuk dimuat (stasiun ${K.bongkar})`);
    label('⚖', '#e3e9f2', 'Area Timbang', B(12.6, -10.5, 1.6), `Area Timbang: ${ST[K.pas].n} (stasiun ${K.pas}) dan meja las ${ST[K.las].n} (stasiun ${K.las})`);
    label('⚙', '#f6e7a6', 'Kompresor', B(-14.6, 22.6, 1.9), 'Kompresor: udara tekan untuk mesin uji dan konveyor');
    label('⌂', '#e3e9f2', 'Ruang Ganti', B(12.0, -19.6, 2.3), `Ruang ganti operator: loker, rak helm; juga ${ST[K.seal].n} (stasiun ${K.seal})`);
    label('▤', '#e3e9f2', 'Kantor', B(-6.5, -20.6, 2.0), 'Kantor BPT');
    label('WC', '#e3e9f2', 'WC', B(15.7, -14.0, 1.8), 'WC');
    label('⇄', '#dbe7fb', 'Pintu Masuk · dok truk', B(-17.5, -13.75, 3.0), `Pintu masuk: truk SPBE dibongkar (konveyor ke Area Tabung) dan dimuat (dari ${ST[K.akhir].n}) di sini (stasiun ${K.bongkar})`);
    label('⇠', '#9be3b4', 'Jalur Evakuasi · Keluar', B(-17.5, 6.5, 3.0), 'Jalur evakuasi: pintu keluar darurat di dinding barat');
    label('⇢', '#9be3b4', 'Jalur Evakuasi · Masuk', B(-17.5, -8.7, 3.0), 'Jalur evakuasi: masuk jalur darurat di dinding barat, menyusuri dinding ke pintu keluar');
    s.trucks.forEach(t => { const tv = V(0, 0, 0); t.pin = pin(`<span class="n" style="background:#dbe7fb">⛟</span><span class="t">${t.out ? 'Truk keluar' : 'Truk masuk'} · ${t.plate}</span>`, '', () => tv.copy(t.g.position).setY(3.3), () => select({type: 'truck', t})); t.pin.truck = t; });
  }
  const tmpV = V(0, 0, 0), placed = [], PIN = {[K.cat]: B(14.4, 8.0, 0)};   // the booth's pin sits over its east arm, off the chain
  function placePins() {
    const w = host.clientWidth, h = host.clientHeight; placed.length = 0;
    for (const p of pins) {
      const wp = p.world();
      if (!wp || (p.truck && !p.truck.g.visible)) { p.el.style.display = 'none'; continue; }
      tmpV.copy(wp).project(camera);
      if (tmpV.z > 1 || Math.abs(tmpV.x) > 1.1 || Math.abs(tmpV.y) > 1.1) { p.el.style.display = 'none'; continue; }
      const x = (tmpV.x + 1) / 2 * w, y = (1 - tmpV.y) / 2 * h;
      let lift = 0;                                  // a pin that would cover an earlier one rises on a longer stem
      const hits = l => placed.some(([qx, qy]) => Math.abs(qx - x) < 26 && Math.abs(qy - (y - l)) < 36);
      while (lift < 72 && hits(lift)) lift += 36;
      if (!p.st && hits(lift)) { p.el.style.display = 'none'; continue; }
      placed.push([x, y - lift]);
      p.el.style.display = ''; p.el.style.left = x + 'px'; p.el.style.top = y + 'px'; p.el.style.setProperty('--lift', lift + 'px');
    }
  }

  // ---------- selection + picking ----------
  let sel = null;
  function select(s) {
    sel = s;
    if (s?.type === 'cyl' && s.c.s !== 'gone' && s.c.s !== 'scrap') flyTo(s.c.pos.clone().setY(0), V(-11, 12, 15), 1.1);
    if (s?.type === 'station') flyTo(PIN[s.k] ?? STPOS[s.k], s.k === K.las || s.k === K.anneal ? V(-8, 12, 13) : V(-9, 10, 12), 1.1);
    if (s?.type === 'truck') { if (s.t.g.visible) flyTo(s.t.g.position.clone().setY(0), V(-11, 11, 14), 1.1); else toast('Truk sedang di SPBE'); }
    refreshUI(true);
  }
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  let down = null;
  on(canvas, 'pointerdown', e => { down = e.button === 0 ? [e.clientX, e.clientY] : null; });   // left button / touch only
  on(canvas, 'pointerup', e => {
    if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 5) return;
    const r = canvas.getBoundingClientRect();
    ndc.set((e.clientX - r.left) / r.width * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1); ray.setFromCamera(ndc, camera);
    const hit = ray.intersectObjects(bpt.pick, true)[0];
    if (!hit) return;
    if (hit.object === bpt.inst) { const c = bpt.slots[hit.instanceId]; if (c) select({type: 'cyl', c}); return; }
    let o = hit.object; while (o && o.userData.st === undefined && !o.userData.truck) o = o.parent;
    if (o?.userData.truck) select({type: 'truck', t: o.userData.truck});
    else if (o) select({type: 'station', k: o.userData.st});
    else select(null);
  });

  // ---------- UI ----------
  const $ = byId;                                         // lookups inside this twin's shadow root
  let tab = 'st', lastHTML = {};
  const setHTML = (el, html) => { if (lastHTML[el.id] !== html) { el.innerHTML = html; lastHTML[el.id] = html; } };
  function toast(msg) { const t = $('toast'); t.textContent = msg; t.classList.add('show'); clearTimeout(toast.h); toast.h = timers.toast = setTimeout(() => t.classList.remove('show'), 1500 + 55 * msg.length); }

  function kpis() {
    const s = bpt, D = data?.kpis;
    if (D) return [['Tabung hari ini', num(D.processed), `data ${esc(data.date_label)}`],
      ['Functional Test', num(D.functional_test), `uji tekan · ${num(D.afkir_pengembangan)} afkir`], ['Lolos', pct(D.pass_rate) + '%', 'rentang 4,950–5,050 kg'],
      ['Afkir', num(D.afkir), `${num(D.afkir_bocor)} bocor · ${num(D.afkir_pengembangan)} uji tekan · ${num(D.afkir_tebal)} tebal · ${num(D.afkir_berat)} berat`],
      ['Operator', num(D.operators), 'Shift A · tanpa identitas']];
    return [['Tabung hari ini', num(s.done + s.afkir), `<em>▲ ${num(s.doneLive + s.afkirLive)}</em> sejak dibuka`], ['Lolos', pct(s.passRate) + '%', 'rentang 4,950–5,050 kg'],
      ['Afkir', num(s.afkir), `<em style="color:#b4161b">▲ ${num(s.afkirLive)}</em> ke kandang`], ['Operator', OPERATORS, 'Shift A · tanpa identitas']];
  }
  function sitePanel(s) {
    const D = data?.kpis, done = D ? D.processed : s.done + s.afkir, pass = D ? D.pass_rate : s.passRate, afk = D ? D.afkir : s.afkir;
    const afkirList = data ? (data.recent_afkir || []).map(r => `<div class="li" data-open="Retest Tabung|${esc(r.name)}"><span class="dot" style="background:var(--red)"></span>${esc(r.tabung)}<span class="r mut">${esc(r.alasan_afkir)}</span></div>`).join('')
      : s.recentAfkir.slice(0, 4).map(c => `<div class="li" data-cyl="${c.id}"><span class="dot" style="background:var(--red)"></span>${c.id}<span class="r mut">${c.reason}</span></div>`).join('');
    const busiest = ST.flatMap((st, k) => st.gone ? [] : [{k, ...s.stationState(k)}]).sort((a, b) => b.queue - a.queue).slice(0, 4);
    return `<div class="ph"><div class="ic">BPT</div><div><div class="ey">Bengkel Pemeliharaan Tabung · BPT-${esc(s.code)}</div><h3>${esc(s.name)}</h3><div class="mut">${esc(s.area)}</div></div></div>
    <div class="chips"><span class="chip ok">Operasional</span><span class="chip">${ST.filter(x => !x.gone && x.auto).length} auto · ${ST.filter(x => !x.gone && !x.auto).length} manual</span><span class="chip rec">${ST.filter(x => x.cam).length} kamera audit</span><span class="chip">Produksi · Annealing · Kantor</span>${data ? `<span class="chip">Data PERTA PAS · ${esc(data.date_label)}</span>` : ''}</div>
    <div class="grid">
      <div class="st"><small>Diproses hari ini</small><b>${num(done)}</b><div class="pb"><i style="width:${Math.min(100, 100 * done / DAY_TARGET)}%"></i></div><small>target ${num(DAY_TARGET)}</small></div>
      <div class="st"><small>Di lini sekarang</small><b>${s.cyl.filter(c => c.s === 'move').length}</b><small>tabung 3 kg</small></div>
      <div class="st"><small>Lolos</small><b>${pct(pass)}%</b></div>
      <div class="st"><small>Afkir</small><b>${num(afk)}</b></div>
    </div>
    <h4>Antrian terpanjang</h4>${busiest.map(b => `<div class="li" data-st="${b.k}"><span class="dot" style="background:${ST[b.k].auto ? COL.auto : COL.manual}"></span>${b.k} · ${esc(ST[b.k].n)}<span class="r mut">${b.queue} antre</span></div>`).join('')}
    <h4>Afkir terbaru</h4>${afkirList || '<div class="mut">Belum ada</div>'}`;
  }
  function stationPanel(k) {
    const s = bpt, st = ST[k], ss = s.stationState(k);
    const rows = (PARAMS[st.key] || []).map(([a, b]) => `<div class="row"><span>${a}</span><span>${b}</span></div>`).join('');
    const D = data?.kpis;
    const lanes = k === K.pas ? `<h4>Jalur sortir PAS hari ini</h4><div class="chips">${Object.entries(D ? D.lanes : s.lanes).map(([n, v]) => `<span class="chip ${n === 'AFKIR' ? 'bad' : n === 'OK' ? 'ok' : ''}">${n} · ${num(v)}</span>`).join('')}</div>`
      : k === K.hydro ? `<h4>Gagal uji hari ini</h4><div class="chips"><span class="chip bad">AFKIR · ${num(D ? D.afkir_pengembangan : s.hydroAfkir)}</span></div>` : '';
    return `<div class="ph"><div class="ic" style="background:${st.auto ? COL.auto : COL.manual};color:#0f1b33">${k}</div><div><div class="ey">Stasiun ${k} · ${st.auto ? 'Otomatis' : 'Manual'}</div><h3>${esc(st.n)}</h3><div class="mut">${st.src}</div></div><button class="x" data-close>×</button></div>
    <div class="chips"><span class="chip ${st.auto ? 'auto' : 'man'}">${st.auto ? 'Auto' : 'Manual'}</span>${st.down ? `<span class="chip bad">${st.down.txt}</span>` : `<span class="chip ${ss.held ? 'warn' : ss.busy ? 'ok' : ''}">${ss.held ? 'Tertahan' : ss.busy ? 'Memproses' : 'Siap'}</span>`}${st.cam ? `<span class="chip rec">${st.cam} merekam</span>` : ''}${st.ops ? `<span class="chip">${st.ops} operator · Shift A</span>` : ''}</div>
    <div class="grid">
      <div class="st"><small>Diproses hari ini</small><b>${num(data ? data.per_station?.[st.no] || 0 : s.processed(k))}</b></div>
      <div class="st"><small>Antrian</small><b>${ss.queue}</b></div>
      <div class="st" style="grid-column:1/-1"><small>Di stasiun</small><b style="font-size:13px">${ss.cur ? `<span class="li" data-cyl="${ss.cur.id}" style="padding:0">${ss.cur.id}</span>` : '—'}</b></div>
    </div>${rows}${lanes}${st.ws ? `<div class="li" data-open="Workstation|${esc(st.ws)}">Buka workstation di PERTA PAS →</div>` : ''}
    ${k === K.pas && data ? `<h4>Retest terakhir · PERTA PAS</h4>${(data.recent || []).map(r => `<div class="li" data-open="Retest Tabung|${esc(r.name)}"><span class="mut">${esc(String(r.waktu_baca).slice(11, 19))}</span> ${esc(r.tabung)}<span class="r mut">${r.berat_aktual ? kg(r.berat_aktual * 1000) + ' kg → ' : ''}${esc(r.jalur_pas || r.alasan_afkir)}</span></div>`).join('') || '<div class="mut">Belum ada</div>'}` : ''}
    <h4>${data ? 'Alur simulasi <span class="sim">· bukan data</span>' : 'Catatan terakhir'}</h4>${s.hist[k].map(r => `<div class="li" data-cyl="${r.id}"><span class="mut">${r.t}</span> ${r.id}<span class="r mut">${r.h}</span></div>`).join('') || '<div class="mut">Menunggu tabung…</div>'}`;
  }
  const heldAtPas = c => c.s === 'move' && c.route[c.leg].p === 'U' && c.d >= PATHS.U.len - 1e-6 && !(c.wait > 0);
  const atUnhook = c => c.s === 'move' && c.wait > 0 && PATHS[c.route[c.leg].p].stops[c.si - 1]?.k === 'unhook';
  const atSt = c => heldAtPas(c) ? K.pas : Math.min(ST.length - 1, Math.max(1, c.wait > 0 && c.at ? c.at : c.next));
  function where(c) {
    const p = pathOf(c);
    if (p === 'cage') return 'Kandang afkir';
    if (c.s === 'scrap') return 'Diangkut dari kandang afkir';
    if (atUnhook(c)) return 'Turun gantungan';
    if (heldAtPas(c)) return `${ST[K.pas].n} · tunggu sortir`;
    if (c.s === 'load') return 'Dimuat ke truk';
    if (c.s === 'carry') return c.welded ? 'Troli → jalur OK (stamping)' : 'Troli → meja las';
    if (c.s === 'gudang') return {antre: 'Meja las · antre', las: 'Meja las · dilas', siap: 'Meja las · tunggu troli'}[c.g];
    if (p.startsWith('afkir') || c.rej) return 'Ke kandang afkir';
    if (p === 'PLAT') return 'Jalur PLAT · tunggu troli';
    if (p === 'A' && c.d >= PATHS.A.len - 1e-3) return 'Tunggu digantung · sandblast';
    if (p === 'OK' && c.d >= PATHS.OK.len - 1e-3) return 'Booth cat · tunggu digantung';
    return esc(ST[atSt(c)].n);
  }
  function cylStatus(c) {
    if (c.s === 'cage' || c.s === 'scrap') return `<span class="chip bad">Afkir · ${c.reason}</span>`;
    if (c.s === 'gone' || c.s === 'load') return `<span class="chip ok">Selesai · dimuat ke truk</span>`;
    const w = where(c);
    if (pathOf(c).startsWith('afkir') || c.rej) return `<span class="chip warn">${w}</span>`;
    return `<span class="chip ok">${w === ST[atSt(c)].n ? 'Di lini · stasiun ' + atSt(c) : w}</span>`;
  }
  function cylPanel(c) {
    const p = plates(c.w0), L = c.log, pas = !!L[K.pas], done = !!L[K.akhir];
    const img = k => L[k] ? `IMG-${bpt.code}-${String(k).padStart(2, '0')}-${L[k].t.replace(/:/g, '')}.jpg` : '—';
    return `<div class="ph"><div class="ic" style="background:#eef8dc;color:#4d7a0f">3kg</div><div><div class="ey">Tabung LPG 3 kg · ${c.doc}</div><h3>${c.id}</h3><div class="mut">Thn. buat ${c.year} · ${c.spbe}</div></div><button class="x" data-close>×</button></div>
    <div class="chips">${data ? '<span class="chip warn">Simulasi</span>' : ''}${cylStatus(c)}${pas && p <= 4 ? `<span class="chip">Jalur ${p > 0 ? 'PLAT · ' + p + ' plat' : 'OK'}</span>` : ''}</div>
    <div class="grid">
      <div class="st"><small>Berat awal</small><b>${pas ? kg(c.w0) + ' kg' : '—'}</b></div>
      <div class="st"><small>Plat ditambah</small><b>${pas ? (p > 4 ? '> 4' : Math.max(0, p)) : '—'}</b></div>
      <div class="st"><small>Berat akhir</small><b>${done ? kg(finalW(c)) + ' kg' : '—'}</b></div>
      <div class="st"><small>Pengembangan</small><b>${L[K.hydro] ? pct(c.exp) + '%' : '—'}</b></div>
    </div>
    <div class="row"><span>Posisi</span><span>${c.s === 'gone' ? 'Truk ke SPBE' : where(c)}</span></div>
    <div class="row"><span>Masa uji s.d.</span><span>${c.s === 'cage' || c.s === 'scrap' ? '— (afkir)' : L[K.stamp] ? DUE : 'setelah stamping'}</span></div>
    <div class="row"><span>Bukti kamera</span><span>${img(K.hydro)}</span></div>
    ${pas ? `<div class="row"><span>Bukti timbang</span><span>${img(K.pas)}</span></div>` : ''}`;
  }
  function truckPanel(t) {
    return `<div class="ph"><div class="ic">⛟</div><div><div class="ey">Truk SPBE · ${t.out ? 'Keluar' : 'Masuk'}</div><h3>${t.plate}</h3><div class="mut">${t.spbe}</div></div><button class="x" data-close>×</button></div>
    <div class="chips"><span class="chip ${t.st === 'dock' ? 'ok' : ''}">${t.status}</span></div>
    <div class="grid"><div class="st"><small>Muatan</small><b>${t.n}/24</b><div class="pb"><i style="width:${100 * t.n / 24}%"></i></div></div><div class="st"><small>Jenis</small><b style="font-size:13px">${t.out ? 'Tabung siap edar' : 'Tabung jatuh tempo retest'}</b></div></div>
    <div class="row"><span>Dok</span><span>${t.out ? 'Pintu Masuk · dok keluar (selatan)' : 'Pintu Masuk · dok masuk (utara)'}</span></div>`;
  }
  function table() {
    const s = bpt;
    if (tab === 'st') return `<table><thead><tr><th>#</th><th>Stasiun</th><th>Mode</th><th>Antrian</th><th>Status</th></tr></thead><tbody>${ST.map((st, k) => { if (st.gone) return ''; const ss = s.stationState(k);
      return `<tr data-st="${k}"><td>${k}</td><td>${esc(st.n)}</td><td><span class="chip ${st.auto ? 'auto' : 'man'}">${st.auto ? 'Auto' : 'Manual'}</span></td><td>${ss.queue}</td><td>${st.down ? `<span class="chip bad">${st.down.txt}</span>` : ss.held ? '<span class="chip warn">Tertahan</span>' : ss.busy ? '<span class="chip ok">Memproses</span>' : '<span class="chip">Siap</span>'}</td></tr>`; }).join('')}</tbody></table>`;
    if (tab === 'cy') return `<table><thead><tr><th>Tabung</th><th>Posisi</th><th>Berat</th><th>Status</th></tr></thead><tbody>${[...s.cyl].sort((a, b) => (b.s === 'move') - (a.s === 'move') || b.next - a.next || b.d - a.d).slice(0, 12).map(c =>
      `<tr data-cyl="${c.id}"><td>${c.id}</td><td>${where(c)}</td><td>${c.log[K.pas] ? kg(c.w0) : '—'}</td><td>${c.s === 'cage' ? '<span class="chip bad">Afkir</span>' : pathOf(c).startsWith('afkir') ? '<span class="chip warn">Samping</span>' : '<span class="chip ok">Lini</span>'}</td></tr>`).join('')}</tbody></table>`;
    return `<table><thead><tr><th>Plat</th><th>Arah</th><th>Muatan</th><th>Status</th></tr></thead><tbody>${s.trucks.map((t, i) =>
      `<tr data-truck="${i}"><td>${t.plate}</td><td>${t.out ? 'Keluar → SPBE' : 'Masuk ← SPBE'}</td><td>${t.n}/24</td><td><span class="chip ${t.st === 'dock' ? 'ok' : ''}">${t.status}</span></td></tr>`).join('')}</tbody></table>`;
  }
  function refreshUI(force) {
    if (force) lastHTML = {};
    $('clock').textContent = clock();
    setHTML($('kpis'), kpis().map(([a, b, c]) => `<div class="kpi card"><small>${a}</small><b>${b}</b><div class="s">${c}</div></div>`).join(''));
    const s = bpt;
    setHTML($('panel'), sel?.type === 'station' ? stationPanel(sel.k) : sel?.type === 'cyl' ? cylPanel(sel.c) : sel?.type === 'truck' ? truckPanel(sel.t) : sitePanel(s));
    $('tblSite').textContent = s.name;
    setHTML($('tbody'), table());
    for (const st of ST) st.pin?.el.classList.toggle('on', sel?.type === 'station' && ST[sel.k] === st);
  }
  // delegated taps: remember what was pressed and act on release when the pointer barely moved, so touch-scrolling a list never selects
  // and the 4 Hz re-render between press and release can't swallow the tap
  const TAP = '[data-st],[data-cyl],[data-truck],[data-close],[data-tab],[data-open]';
  const tapData = el => ({...el.dataset, close: el.hasAttribute('data-close')});
  function tapAct(d) {
    if (d.open) { const [dt, name] = d.open.split('|'); return opts.onOpen?.(dt, name); }
    if (d.tab) { tab = d.tab; root.querySelectorAll('.tabs button').forEach(b => b.classList.toggle('on', b.dataset.tab === d.tab)); refreshUI(true); return; }
    if (d.close) return select(null);
    if (d.st) return select({type: 'station', k: +d.st});
    if (d.truck) return select({type: 'truck', t: bpt.trucks[+d.truck]});
    if (d.cyl) { const c = bpt.cyl.find(x => x.id === d.cyl) || bpt.recentAfkir.find(x => x.id === d.cyl); if (c) select({type: 'cyl', c}); else toast(d.cyl + ' sudah keluar dari lini'); }
  }
  let press = null;
  on(root, 'pointerdown', e => { const el = e.button === 0 && e.target.closest(TAP); press = el ? {d: tapData(el), x: e.clientX, y: e.clientY} : null; });
  on(root, 'pointerup', e => { const p = press; press = null; if (p && Math.hypot(e.clientX - p.x, e.clientY - p.y) < 6) tapAct(p.d); });
  on(root, 'pointercancel', () => { press = null; });
  on(root, 'click', e => { const el = e.detail === 0 && e.target.closest(TAP); if (el) tapAct(tapData(el)); });   // keyboard Enter/Space on a button
  $('zin').onclick = () => camera.position.lerp(controls.target, .25);
  $('zout').onclick = () => camera.position.sub(controls.target).multiplyScalar(1.3).add(controls.target);
  const ikhtisar = () => !matchMedia('(max-width:760px)').matches ? [CENTER, SITE_OFF] : [V(3.4, 0, -8.2), SITE_OFF.clone().multiplyScalar(2.2)];
  on($('panel'), 'click', e => { if (e.target.closest('.ph') && !$('panel').querySelector('[data-close]')) $('panel').classList.toggle('lipat'); });
  $('home').onclick = () => { pins.forEach(q => q.el.classList.remove('open')); select(null); flyTo(...ikhtisar(), 1.2); };
  $('plan').onclick = () => { flyTo(V(-4, 0, 0), V(0, 108, .01), 1.4); };
  const qEl = $('q');
  qEl.addEventListener('focus', () => { qEl.placeholder = `Cari tabung (mis. ${bpt.code}-${String(bpt.seq).padStart(6, '0')}), stasiun, truk…`; });
  qEl.addEventListener('keydown', e => {
    if (e.key !== 'Enter') return;
    const q = e.target.value.trim().toLowerCase(); if (!q) return;
    const sn = q.match(/^(?:stasiun\s*)?(\d{1,2})$/);                 // '5' or 'stasiun 5' means a station, never a cylinder id
    if (sn && ST[+sn[1]] && !ST[+sn[1]].gone) return select({type: 'station', k: +sn[1]});
    const c = bpt.cyl.find(x => x.id.toLowerCase() === q) || bpt.cyl.find(x => x.id.toLowerCase().includes(q));
    if (c) return select({type: 'cyl', c});
    const ks = ST.flatMap((s, k) => !s.gone && s.n.toLowerCase().includes(q) ? [k] : []);
    if (ks.length) { if (ks.length > 1) toast('Juga cocok: ' + ks.slice(1).map(k => k + ' · ' + ST[k].n).join(', ')); return select({type: 'station', k: ks[0]}); }
    const t = bpt.trucks.find(x => x.plate.toLowerCase().includes(q));
    if (t) return select({type: 'truck', t});
    if (opts.onSearch) opts.onSearch(e.target.value.trim()); else toast('Tidak ditemukan di ' + bpt.name);   // records: the page opens the form
  });

  // ---------- loop ----------
  function resize() {                                  // sized by the host element; a hidden page reports 0x0 and is skipped
    const w = host.clientWidth, h = host.clientHeight; if (!w || !h) return;
    renderer.setSize(w, h, false); camera.aspect = w / h; camera.updateProjectionMatrix();
  }
  const ro = new ResizeObserver(resize); ro.observe(host); resize();
  function fillHeader() {                               // header facts come from the data, not from hard-coded markup
    const nST = ST.filter(st => !st.gone).length;
    $('siteId').innerHTML = `<span class="tag">${esc(PLANT.code)}</span><span><b>${esc(PLANT.name)}</b><small>${nST} stasiun · 1 lini</small></span>`;
    $('tabSt').textContent = `Stasiun ${nST}`;
    $('contoh').style.display = data ? 'none' : '';  // no DATA CONTOH badge in Desk (Jesse 2026-10-22); the standalone keeps it
  }
  fillHeader();
  $('logo').src = ASSET + 'pas-logo-transparan.png';  // the header's logo without its white paper (Jesse 2026-10-22)
  if (opts.onBack) $('back').onclick = () => opts.onBack(); else $('back').remove();
  sun.position.set(-26, 46, 22);                         // light, pins and panels are ready on the first frame; the intro flight starts at once
  camera.position.copy(CENTER).add(INTRO_OFF); controls.target.copy(CENTER);
  buildPins(); refreshUI(true); flyTo(...ikhtisar(), 2.6);

  const clk = new THREE.Clock();
  let uiT = 0, ledT = 0, failed = false;
  // a wheel over a station pin still zooms (and scrolls out to the map): pins sit over the canvas and take pointer events
  on(byId('pins'), 'wheel', e => canvas.dispatchEvent(new WheelEvent('wheel', e)), {passive: true});
  let hits = [];
  if (opts.onPeta) on(canvas, 'wheel', e => {
    if (e.deltaY <= 0 || fly || camera.position.distanceTo(controls.target) < controls.maxDistance - 3) { hits = []; return; }
    const t = performance.now(); hits = hits.filter(x => t - x < 600).concat(t);
    if (hits.length >= 3) { hits = []; opts.onPeta(); }
  }, {passive: true});
  const loop = () => {
    try {
      const dt = Math.min(clk.getDelta(), .05);
      bpt.step(dt);
      if (fly) {
        fly.t += dt; const k = ease(Math.min(1, fly.t / fly.dur));
        camera.position.lerpVectors(fly.p0, fly.p1, k); controls.target.lerpVectors(fly.t0, fly.t1, k);
        camera.position.y += Math.sin(k * Math.PI) * fly.p0.distanceTo(fly.p1) * .12;
        if (k >= 1) { fly = null; controls.enabled = true; }
      }
      ledT += dt; mat.camLed.color.set(ledT % 1.2 < .6 ? '#e5262b' : '#5a1013');
      controls.update();
      renderer.render(scene, camera);
      placePins();
      if ((uiT += dt) > .25) { uiT = 0; refreshUI(); }
    } catch (err) { if (!failed) { failed = true; console.error('BPT Live loop:', err); } }   // keep the loop alive; report once
  };
  renderer.setAnimationLoop(loop);
  return {
    update(snap) { applyData(snap); fillHeader(); buildPins(); refreshUI(true); },
    // Asisten BPT moves the camera with this (bpt/asisten.py kendali_twin): the same moves as a pin tap and the buttons.
    // {aksi: 'stasiun', stasiun: 1..19} | {aksi: 'zoom_masuk' | 'zoom_keluar', kali: 1..5} | {aksi: 'awal' | 'denah'}
    perintah({aksi, stasiun, kali} = {}) {
      const n = Math.min(Math.max(Math.round(+kali) || 1, 1), 5);
      if (aksi === 'stasiun') {
        const no = +stasiun, k = data ? ST.findIndex(s => s.no === no) : no;   // the Asisten counts records (bpt_stasiun): the station that record matched
        if (!Number.isInteger(k) || !ST[k] || ST[k].gone) return false;
        select({type: 'station', k});
        return true;
      }
      if (aksi === 'zoom_masuk' || aksi === 'zoom_keluar') {
        const off = camera.position.clone().sub(controls.target).multiplyScalar(aksi === 'zoom_masuk' ? .75 ** n : 1.3 ** n);
        off.setLength(Math.min(Math.max(off.length(), controls.minDistance), controls.maxDistance));
        flyTo(controls.target.clone(), off, .7);
        return true;
      }
      if (aksi === 'awal') { $('home').onclick(); return true; }
      if (aksi === 'denah') { $('plan').onclick(); return true; }
      return false;
    },
    pause() { renderer.setAnimationLoop(null); },
    resume() { clk.getDelta(); renderer.setAnimationLoop(loop); },
    dispose() {                                         // a page that is really removed releases its WebGL context and listeners
      renderer.setAnimationLoop(null); ac.abort(); ro.disconnect(); Object.values(timers).forEach(clearTimeout); controls.dispose();
      scene.traverse(o => { o.geometry?.dispose(); [].concat(o.material || []).forEach(m => { m.map?.dispose(); m.dispose(); }); });
      renderer.dispose(); renderer.forceContextLoss(); root.innerHTML = '';
    },
  };

}
