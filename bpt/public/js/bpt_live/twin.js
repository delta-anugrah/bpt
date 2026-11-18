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

  const PLANT = {code: 'SMD', name: 'PT Sumedang Indah', area: 'Kab. Sumedang, Jawa Barat', plate: 'Z', base: 1412, speed: 1.0};
  let DAY_TARGET = 2000;

  // The 18 steps of Panduan BPT 2025 §7 (p.59-67) in that order, as in bpt-overhaul/research/standard_relayout.md and the ERP's
  // Jejak Proses (gtm-os/rbs_03_jejak.py), plus seal tape split out of §7.18 Pasangan Valve as its own station 16, in the ruang
  // ganti, as at PT Sumedang Indah (Jesse 2026-10-29): 19 stations.
  // Index = station number. key: stable role id; xy: plan point; path: the conveyor it stands
  // on (none = off the line); ops: operators there; ring: floor ring radius (≥ 2 = a room, outline only); src: the ERP's data source.
  const ST = [
    {gone: true},                                                    // no station 0; kept so index = station number
    {key: 'bongkar', n: 'Membongkar dan Memuat Tabung', auto: false, ops: 2, xy: [-.4, -6.4], dwell: 0, ring: 0, src: 'Truk SPBE · troli'},
    {key: 'seleksi', n: 'Seleksi Tabung', auto: false, ops: 1, xy: [-.4, -3.7], path: 'A', dwell: .7, ring: .9, src: 'Pemindai seri · timbangan digital'},
    {key: 'evak', n: 'Evakuasi Gas', auto: true, ops: 0, xy: [-.4, -1.7], path: 'A', dwell: .9, ring: 1, src: 'Mesin evakuasi gas · sensor tekanan'},
    {key: 'leak', n: 'Leakage Test', auto: true, ops: 0, xy: [-.4, .9], path: 'A', dwell: 1, ring: 1, src: 'Bak test · sensor tekanan'},
    {key: 'valve', n: 'Pelepasan Valve', auto: true, ops: 0, xy: [-.4, 2.8], path: 'A', dwell: .7, ring: .55, src: 'Mesin buka/pasang valve'},
    {key: 'vtest', n: 'Test Valve Awal', auto: false, ops: 1, xy: [1.6, 2.8], dwell: .7, ring: .9, src: 'Valve tester'},
    {key: 'press', n: 'Perbaikan Handguard dan Footring', auto: true, ops: 0, xy: [-.4, 3.9], path: 'A', dwell: .7, ring: .5, src: 'Mesin press · kamera'},
    {key: 'hydro', n: 'Functional Test / Uji Tekan Tabung', auto: false, ops: 1, cam: 'CAM 1', xy: [-.4, 6.0], path: 'A', dwell: 1.4, ring: 1.5, src: 'Kit audit S1 · CAM 1'},
    {key: 'blast', n: 'Sandblasting Tabung', auto: false, ops: 1, xy: [-5.6, 8.0], path: 'A', dwell: 1.4, ring: 1.4, src: 'Mesin sandblasting'},
    {key: 'ut', n: 'Pemeriksaan Ketebalan Plat Body Tabung', auto: false, ops: 1, xy: [-7.6, 8.0], path: 'A', dwell: .6, ring: .45, src: 'Metal thickness gauge (ultrasonik)'},
    {key: 'dalam', n: 'Pemeriksaan Bagian Dalam Tabung', auto: false, ops: 1, xy: [-8.6, 8.0], path: 'A', dwell: .6, ring: .45, src: 'Kamera inspeksi'},
    {key: 'pas', n: 'Penimbangan Tabung', auto: true, ops: 0, cam: 'CAM 2', xy: [-9.9, 8.0], path: 'A', dwell: .8, ring: .75, src: 'PERTA PAS · CAM 2 · 0,002 kg'},
    {key: 'las', n: 'Penambahan Plat Balancer', auto: false, ops: 3, xy: [-14.6, 8.6], dwell: 1.4, ring: 2.1, src: 'Stasiun las · timbang ulang · 2 juru las + 1 operator troli'},
    {key: 'stamp', n: 'Stamping / Pemarkaan', auto: false, ops: 1, xy: [-9.0, 11.4], path: 'OK', dwell: .6, ring: .6, src: 'Alat stamping · foto'},
    {key: 'cat', n: 'Pengecatan dan Penyablonan Tabung', auto: false, ops: 3, xy: [2.6, 12.0], path: 'C', dwell: 1.4, ring: .95, src: 'Booth cat · konveyor gantung'},
    {key: 'seal', n: 'Seal Tape Valve', auto: false, ops: 2, xy: [14.45, 2.9], dwell: .6, ring: 2, src: '2 mesin seal tape · ruang ganti'},
    {key: 'pasang', n: 'Pasangan Valve', auto: true, ops: 0, xy: [4.0, 5.6], path: 'F', dwell: .8, ring: .9, src: 'Mesin pasang valve · torsi meter'},
    {key: 'leak2', n: 'Leakage Test Akhir', auto: true, ops: 0, xy: [4.0, 2.0], path: 'F', dwell: 1, ring: 1, src: 'Bak test · sensor tekanan'},
    {key: 'akhir', n: 'Penimbangan Akhir · Uji Kualitas Cat', auto: true, ops: 1, xy: [6.4, -4.2], path: 'F', dwell: .8, ring: .7, src: 'Timbangan inline · coating thickness tester'},
  ];
  const K = Object.fromEntries(ST.flatMap((s, i) => s.key ? [[s.key, i]] : []));   // role -> station number
  let OPERATORS = ST.reduce((a, s) => a + (s.ops || 0), 0);
  console.assert(ST.length === 20 && Object.keys(K).length === 19, '19 stations');
  const PARAMS = {
    bongkar: [['Alat', 'Troli tangan (§5.23)'], ['Dok', 'Masuk & keluar · lantai setinggi bak truk, 110 cm (§8.1)']],
    seleksi: [['Dicatat', 'Nomor seri + timbang awal (Tabel 4.2 #2)'], ['Kelas', 'R1–R4 (§7.3)']],
    evak: [['Selesai bila', 'Manometer 0, diulang (§7.4)'], ['Kavitas', '6 (§5.7)']],
    leak: [['Tekanan', '8 kg/cm² · terendam di bak test (§7.5)'], ['Dicek', 'Valve, las neck ring, las body'], ['Kavitas', '6 (§5.6)']],
    valve: [['Mesin', 'Buka/pasang valve, pneumatik (§5.8)'], ['Valve', `Ke bangku Test Valve Awal (stasiun ${K.vtest})`]],
    vtest: [['Tekanan', '12 kg/cm² · valve terendam (§7.7)'], ['Gagal', 'Valve afkir → diganti baru'], ['Kavitas', '6 (§5.9)']],
    press: [['Mesin', 'Press hidrolik (§5.11)'], ['Gagal', 'Perlu ganti / las → afkir (§7.8)']],
    hydro: [['Tekanan uji', '18,6 kg/cm² (§7.9)'], ['Tahan', '30 detik'], ['Batas pengembangan', '≤ 10 % (p²/p¹ × 100 %)'], ['Kavitas', '8 (§5.10)'],
      ['Operator', 'Di balik pagar · ear plug'], ['Gagal uji', 'Afkir → kandang'], ['Bukti', 'CAM 1 · foto per tabung']],
    blast: [['Neck ring', 'Ditutup cap karet (§7.10)'], ['Lolos', 'Tanpa sisa cat'], ['Mesin', 'Tertutup, umpan tembus (§5.2)']],
    ut: [['Alat', 'Metal thickness gauge ultrasonik (§5.18)'], ['Titik ukur', '4 · badan + lengkungan (§7.11)'], ['Minimum 3 kg', '1,905 mm (Tabel 7.2)']],
    dalam: [['Alat', 'Senter fleksibel · kamera inspeksi (§5.15)'], ['Gagal', 'Kotoran tak terangkat / korosi → afkir (§7.12)']],
    pas: [['Resolusi', '0,002 kg (§5.14)'], ['Target berat', '5,000 kg'], ['Plat balancer', '0,05 kg · maks 4 (§7.14)'],
      ['Jalur keluar', 'OK → stamping · PLAT → troli ke gudang las · AFKIR → kandang'], ['Bukti', 'CAM 2 · foto timbangan']],
    las: [['Lokasi', 'Gudang · ruang las'], ['Rumus plat', '⌊(5,000 − berat) ÷ 0,05⌋ · 0 jika ≥ 4,950 kg'], ['Las', '≥ 2 cm · juru las bersertifikat (§7.14)'],
      ['Angkut', 'Operator + troli, masuk & keluar']],
    stamp: [['Masa uji', '+5 tahun dari stempel terakhir (§7.15)'], ['Alat', 'Stamping manual (§5.13)']],
    cat: [['Booth', 'Tirai air · konveyor gantung (§5.3)'], ['Tebal cat', '≥ 40 µm (Tabel 4.2 #16)'], ['Sablon', 'Logo PERTAMINA · neck ring merah · inisial BPT 8 × 8 cm (§7.17)']],
    seal: [['Mesin', '2 mesin seal tape (meja kecil)'], ['Seal tape', 'Valve tirus · sisa 3–4 ulir (§7.18)'], ['Lokasi', 'Ruang ganti (bersama loker)'],
      ['Valve', `Dari peti OK stasiun ${K.vtest} → stasiun ${K.pasang}`]],
    pasang: [['Torsi', '11 Nm (Tabel 4.2 #19)'], ['Valve', `Sudah diseal tape di stasiun ${K.seal}`]],
    leak2: [['Tekanan', '8 kg/cm² · terendam di bak test (§7.19)'], ['Dicek', 'Valve, las neck ring, las body']],
    akhir: [['Berat', 'Sesuai spesifikasi tabung (Tabel 4.2 #21 p.28)'], ['Rentang lolos', '4,950–5,050 kg (aturan RBS)'],
      ['Uji kualitas cat', 'Sampel per SNI 1452 · cross cut (Tabel 4.2 #22 p.28, Lampiran 1.1 p.89)'], ['Tebal cat', '≥ 40 µm (Tabel 4.2 #16 p.27)'], ['Lalu', `Dimuat ke truk (stasiun ${K.bongkar})`]],
  };
  const HASIL = {                                                  // the log line each station writes, with the standard's numbers
    bongkar: () => 'Diterima dari SPBE',
    seleksi: () => 'Kelas R3 · seri terbaca',
    evak: () => 'Manometer 0',
    leak: () => '8 kg/cm² · tanpa bocor',
    valve: () => 'Valve dilepas',
    vtest: () => '12 kg/cm² · rapat',
    press: () => 'Sesuai standar',
    hydro: c => `18,6 kg/cm² · 30 dtk · p²/p¹ ${pct(c.exp)} %${c.exp > 10 ? ' · gagal' : ''}`,
    blast: () => 'Bersih',
    ut: c => `min ${mm(c.tp)} mm (≥ 1,905)`,
    dalam: () => 'Bersih',
    pas: (c, n) => `${kg(c.w0)} kg → ${n > 4 ? 'afkir' : n > 0 ? n + ' plat' : 'tanpa plat'}`,
    las: (c, n) => `${n} plat · ${kg(finalW(c))} kg`,
    stamp: () => `Masa uji s.d. ${DUE}`,
    cat: c => `${c.thick} µm (≥ 40)${c.sablon ? ' · sablon · neck ring merah' : ''}`,   // thickness at the booth; sablon + red neck ring at the sablon spot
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
  sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, {left: -34, right: 34, top: 34, bottom: -34, near: 1, far: 140});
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

  // ---------- plan (bpt-overhaul/research/standard_relayout.md; blender x,y → three x,-z). Every conveyor is a straight run. ----------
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
  // §7 order on the twin's building: line A climbs from the masuk door through stations 2–8, turns west through the blast to the PAS.
  // The PAS sends OK cylinders north to stamping and the paint hook, PLAT ones down the spine to the troli (gudang las, then back onto
  // the OK lane), AFKIR ones to the cage. The paint chain comes back down at x 4.0; the finishing run takes them past pasang valve,
  // the final leak test and the final weigh to the keluar door. trim0/trim1: the belt starts/ends beside the point (a branch, the cage).
  const PATHS = {
    A: new Path([[-.4, -4.2], [-.4, 8.0], [-9.9, 8.0]], {chain: [1, 2]}),
    afkirH: new Path([[-.4, 6.0], [-4.35, 6.0]], {trim0: 1, trim1: 1}),                      // from the hydro stop (its middle head, y 6.0) west into the cage
    S: new Path([[-9.9, 8.0], [-9.9, 5.5]], {trim0: 1}),                                     // PAS spine south: PLAT branch, then AFKIR
    PLAT: new Path([[-9.9, 6.6], [-11.2, 6.6]], {trim0: 1}),                                 // 1–4 plates: waits at the end for the troli
    afkirP: new Path([[-9.9, 5.5], [-5.65, 5.5]], {trim1: 1}),                               // > 4 plates: east into the same cage
    OK: new Path([[-9.9, 8.0], [-10.6, 8.0], [-10.6, 11.4], [-7.4, 11.4]], {trim0: 1}),      // no plates (and welded ones from the troli): stamping, then the paint hook
    C: new Path([[-6.8, 12.0], [10.6, 12.0], [10.6, 10.9], [4.0, 10.9], [4.0, 8.4]], {hang: true}),   // overhead paint chain, z 2.8; unhooked at its end
    F: new Path([[4.0, 8.4], [4.0, -3.0], [6.4, -3.0], [6.4, -4.95]], {chain: [1]}),          // finishing run, ends just inside the keluar door
  };
  const STXY = ST.map(s => s.xy || [0, 0]);
  const lineOf = k => ST[k].path;
  const OFFLINE = ST.flatMap((s, k) => s.gone || s.path ? [] : [k]);   // bongkar, test valve, gudang las: not on a conveyor
  const stop = (pn, x, y, k) => PATHS[pn].stops.push({d: PATHS[pn].dOf(x, y), k});
  ST.forEach((s, k) => s.path && stop(s.path, ...s.xy, k));
  stop('C', 4.0, 8.4, 'unhook');                                    // lifted off the hook onto the finishing run
  Object.values(PATHS).forEach(p => p.stops.sort((a, b) => a.d - b.d));
  for (const [pn, P] of Object.entries(PATHS)) {                   // §7 order: along every run the numbered stops only go up
    const ks = P.stops.map(s => s.k).filter(k => typeof k === 'number');
    console.assert(ks.every((k, i) => !i || k > ks[i - 1]), `§7 order on ${pn}: ${ks}`);
  }
  const STPOS = STXY.map(([x, y]) => B(x, y, 0));
  const STDIR = STXY.map(([x, y], k) => { const p = PATHS[lineOf(k)]; return p ? p.dir(p.dOf(x, y) + .01) : V(0, 0, 1); });
  const UNHOOK = B(4.0, 8.4, 0);
  const END = {F: 'truck', OK: 'hook', PLAT: 'pickup', afkirH: 'cage', afkirP: 'cage'};   // what waits for a cylinder at the end of each run
  // bak test: a tank sunk in a floor pit, its rim just under the chain bed, water just under the rim, ±TANK along the line. A lift cradle
  // at the stop takes the cylinder DIP_D down (valve top, 0.805 over its base, 5 cm under the water) and back up; short bridges of bed
  // run from each tank end to the cradle (±CRADLE). DIP_D moves ≤ .19 m a frame at dt .05, under the hand-off tween's 0.2 m.
  const DIP = new Set([K.leak, K.leak2]), DIP_D = .96, TANK = 1.0, CRADLE = .27, RIM = BELT - .06, WATER = RIM - .04;
  const dipOf = (k, wait) => { const f = 1 - wait / ST[k].dwell; return DIP_D * Math.min(1, 4 * f, 4 * (1 - f)); };   // down 25 %, hold 50 %, up 25 % of the dwell
  const HOLE = {stencilWrite: true, stencilFunc: THREE.NotEqualStencilFunc, stencilRef: 1};   // floor layers skip the pixels a pit opening marked
  Object.assign(mat.slab, HOLE); Object.assign(mat.pad, HOLE); Object.assign(mat.ground, HOLE);
  const OK_DROP = PATHS.OK.dOf(-10.6, 9.6);                         // where the troli sets welded cylinders back on the OK lane
  // gudang las (plan): incoming pallet, two weld tables, done pallet
  const GD = {antre: B(-13.4, 6.6, 0), siap: B(-13.4, 10.6, 0), tables: [B(-15.0, 7.8, .76), B(-15.0, 9.4, .76)]};
  const PORTER = {cap: 12, v: 2.0, tick: .15, turn: 5};           // ONE troli operator does every carry, on one loop; turns at most 5 rad/s
  // loop in the walkway west of the OK lane (x -10.85..-12.2): PLAT lane end -> gudang las (door y 7.2..8.8) -> OK lane at (-10.6, 9.6)
  // -> back. The cart rides in front of him; he stands with his back to the PLAT lane, backs out of the gudang and backs down to the
  // PLAT lane (`rev` segments), so he only turns where the walkway meets the door. At each stop he faces PARK.
  const PARK = {plat: Math.PI / 2, gudang: Math.PI, ok: Math.PI / 2};
  const WALK = {
    platToGudang: new Path([[-11.45, 7.15], [-11.45, 8.0], [-12.6, 8.0]], {h: 0}),
    gudangToOk: new Path([[-12.6, 8.0], [-11.45, 8.0], [-11.45, 8.5]], {h: 0, rev: [1]}),
    okToPlat: new Path([[-11.45, 8.5], [-11.45, 7.15]], {h: 0, rev: [1]}),
  };
  const grid = (ctr, i, out) => out.set(ctr.x - .675 + (i % 4) * .45, .12 + Math.floor(i / 12) * .8, ctr.z - .45 + Math.floor(i / 4) % 3 * .45);
  const CAGE = B(-5.0, 5.5, 0);                                     // the one afkir cage, between the hydro and the PAS reject lanes
  // 7 slots; two stay free where the afkir lanes drop cylinders in: the hydro lane from the east (y 6.0), the PAS lane from the west (y 5.5)
  const CAGE_XY = [[-5.55, 4.95], [-5.0, 4.95], [-4.45, 4.95], [-5.55, 6.05], [-5.0, 6.05], [-5.0, 5.5], [-4.45, 5.5]];
  // masuk (x -0.4) and keluar (x 6.4) on the south wall under the centred line. Trucks back in rear-first (cab out) so they fit side by side;
  // the masuk truck uses the westbound lane (-16.6), the keluar truck the eastbound lane (-14.2), and only one truck manoeuvres on the apron at a time.
  // h -.14 = the yard surface.
  const TRUCK_PATHS = {
    in: [new Path([[70, -16.6], [-3.4, -16.6], [-.4, -13.0], [-.4, -8.0]], {h: -.14, rev: [2, 3]}), new Path([[-.4, -8.0], [-.4, -13.0], [-3.4, -16.6], [-70, -16.6]], {h: -.14})],
    out: [new Path([[-70, -14.2], [9.4, -14.2], [6.4, -11.0], [6.4, -8.0]], {h: -.14, rev: [2, 3]}), new Path([[6.4, -8.0], [6.4, -11.2], [9.4, -14.2], [70, -14.2]], {h: -.14})],
  };
  // status lamps on a post beside the line ([plan x, y, post height]) where no frame or machine stands over the stop; akhir has its own okLamp
  const LAMP = {seleksi: [-1.0, -3.7], press: [.2, 3.9], hydro: [.05, 4.55, 2.48], ut: [-7.6, 8.6], dalam: [-8.4, 8.6], stamp: [-9.0, 12.0]};
  const firstStop = (pn, d) => { const i = PATHS[pn].stops.findIndex(s => s.d > d + 1e-6); return i < 0 ? PATHS[pn].stops.length : i; };

  // ---------- world ----------
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(1400, 1000), mat.ground);
  ground.rotation.x = -Math.PI / 2; ground.position.y = -.17; ground.receiveShadow = true; scene.add(ground);
  const floors = {
    las: new THREE.MeshStandardMaterial({map: tileTexture('#d9826a', '#bf6650', 8, 12), roughness: .85}),
    komp: new THREE.MeshStandardMaterial({map: tileTexture('#f1dc7a', '#dcc560', 8, 7), roughness: .85}),
    kosong: M('#a9bcb2'),
    ganti: new THREE.MeshStandardMaterial({map: tileTexture('#e6ecf4', '#cfd8e5', 8, 14), roughness: .85}),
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
      // 'Diproses hari ini' per station (the PAS is the sum of its lanes); upstream stations run a few ahead, and up to the hydro also saw its rejects
      this.seedCount = ST.map((_, k) => k === K.las ? this.lanes.PLAT : k > K.las ? b + (ST.length - k) * 3 : k === K.pas ? 0
        : pasN + (K.pas - k) * 3 + (k <= K.hydro ? this.hydroAfkir : 0));
      this.doneLive = 0; this.afkirLive = 0;
      this.count = ST.map(() => 0); this.hist = ST.map(() => []); this.recentAfkir = [];
      this.cyl = []; this.slots = new Array(MAX).fill(null); this.cage = []; this.cageN = 0;
      this.bench = {q: [], cur: null}; this.hookT = 0; this.sealT = 0;
      this.buildShell(); this.buildLine();
      this.trucks = [new Truck(this, 'in'), new Truck(this, 'out')];
      this.pick.push(...this.trucks.map(t => t.g));
      this.inst = new THREE.InstancedMesh(cylGeo, mat.cyl, MAX); this.inst.castShadow = true;
      this.inst.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
      for (let s = 0; s < MAX; s++) { this.inst.setMatrixAt(s, C_HIDE); this.inst.setColorAt(s, C_OLD); }
      // fixed bounds covering the whole building: the computed sphere would only wrap the first frame's cylinders and break picking
      this.inst.boundingSphere = new THREE.Sphere(V(-2, 1.5, -4), 30);
      this.group.add(this.inst); this.pick.push(this.inst);
      [this.valve, this.ring] = [[valveGeo, mat.brass], [ringGeo, mat.red]].map(([geo, m]) => {   // drawn with each cylinder's matrix, or hidden
        const im = new THREE.InstancedMesh(geo, m, MAX); im.instanceMatrix.setUsage(THREE.DynamicDrawUsage); im.boundingSphere = this.inst.boundingSphere;
        for (let s = 0; s < MAX; s++) im.setMatrixAt(s, C_HIDE);
        this.group.add(im); return im;
      });
      this.prefill();
      { const live = this.cyl.filter(c => c.s === 'move'); this.seedCount = this.seedCount.map((v, k) => k > K.las ? b + live.filter(c => c.next > k).length : v); }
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
      box(84, .02, 66, mat.pad, 0, -.16, -1, g).castShadow = false;
      box(150, .03, 5.2, mat.road, 0, -.16, 15.4, g).castShadow = false;           // south road (eastbound -14.2, westbound -16.6) out to where trucks turn round; the apron stays clear
      const dash = new THREE.InstancedMesh(new THREE.BoxGeometry(1.4, .02, .12), M('#ffffff'), 80); let n = 0;
      for (const z of [15.4]) for (let x = -72; x < 72; x += 3.2) { dummy.position.set(x, -.12, z); dummy.rotation.set(0, 0, 0); dummy.scale.set(1, 1, 1); dummy.updateMatrix(); dash.setMatrixAt(n++, dummy.matrix); }
      dash.count = n; g.add(dash);
      // west annex (gudang las, north half) x -17.2..-12.2 | PRODUKSI -12.2..12.2 | east annex (kosong / ruang ganti / kompresor) 12.2..17.2; y -5..13
      const slab = box(29.4, .16, 18, mat.slab, 2.5, -.16, -4, g); slab.castShadow = false; box(5, .16, 8.5, mat.slab, -14.7, -.16, -8.75, g); this.pick.push(slab);   // clicking the floor deselects
      this.floor(12.2, 6.6, 17.2, 13, floors.kosong); this.floor(12.2, -.8, 17.2, 6.6, floors.ganti); this.floor(12.2, -5, 17.2, -.8, floors.komp);
      this.floor(-17.2, 4.5, -12.2, 13, floors.las);
      for (const w of [this.wall(-17.2, 13, 17.2, 13, 5), this.wall(17.2, -5, 17.2, 13, 5)]) {      // Pertamina green bands on the tall walls
        for (const [y, h] of [[0, .5], [4.85, .35]]) { const s = w.clone(); s.material = mat.green; s.scale.set(w.geometry.parameters.width > 1 ? 1 : 1.07, h / 5, w.geometry.parameters.depth > 1 ? 1 : 1.07); s.position.y = y + h / 2; g.add(s); }
      }
      this.wall(-12.2, -5, -1.6, -5, .9); this.wall(.8, -5, 5.2, -5, .9); this.wall(7.6, -5, 17.2, -5, .9);        // south: masuk + keluar under the centred line
      this.wall(-17.2, 4.5, -17.2, 13, .9);                                                                      // west outer wall of the gudang las
      this.wall(-12.2, -5, -12.2, 4.5, .9); this.wall(-12.2, 4.5, -12.2, 7.2, 1.2); this.wall(-12.2, 8.8, -12.2, 13, 1.2);   // produksi west wall (closed) | gudang las door
      this.wall(-17.2, 4.5, -12.2, 4.5, 1.2);
      this.wall(12.2, -5, 12.2, 2.0, 1.2); this.wall(12.2, 3.4, 12.2, 13, 1.2);              // produksi | east annex, ruang ganti door
      this.wall(12.2, -.8, 17.2, -.8, 1.2); this.wall(12.2, 6.6, 17.2, 6.6, 1.2);
      // Pertamina dressing: the BPT name board on the south fascia between the doors (§4.3.14 p.38), the safety board outside masuk
      // (Lampiran 1.2 p.92), APAR at red triangle signs, 4 in the hall + 1 at welding, one 70 kg APAB (§9.3 p.82), green walkways (§8.1)
      for (const x of [.85, 4.95]) { const p = P0(x, -5.35); box(.14, 4.05, .14, mat.green, p.x, 0, p.z, g); }
      board(g, TEX.bpt, 4, 1.2, B(2.9, -5.37, 3.4), 0, mat.green);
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
        s.position.copy(B(-3, 12.83, 4.2)); g.add(s);
      }
      for (const x of [-4.68, -3.6, -2.52]) { const p = B(x, -6.77, -.14); box(.1, 2.45, .06, mat.frame, p.x, p.y, p.z, g); }   // feet of the safety board
      board(g, TEX.safety, 2.21, 1.82, B(-3.6, -6.8, 1.4), 0);
      const apar = (x, y, yaw) => {                  // APAR DCP on the floor, its triangle sign on a post above it, facing into the room
        const p = P0(x, y), f = V(Math.sin(yaw), 0, Math.cos(yaw));
        cyl(.09, .55, mat.red, p.x, 0, p.z, g); cyl(.03, .08, mat.dark, p.x, .55, p.z, g);
        const q = p.clone().addScaledVector(f, -.14); box(.05, 2.2, .05, mat.dark, q.x, 0, q.z, g);
        board(g, TEX.apar, .35, .3, q.clone().addScaledVector(f, .03).setY(2.0), yaw, mat.white);
      };
      apar(-11.85, -4.6, Math.PI / 2); apar(11.85, -4.6, -Math.PI / 2); apar(11.85, 9.6, -Math.PI / 2); apar(-11.85, 12.55, Math.PI / 2);
      apar(-16.85, 5.0, Math.PI / 2);                                                         // welding (gudang las)
      { const p = P0(-11.45, 1.5);                                                            // APAB 70 kg on wheels
        cyl(.2, .85, mat.red, p.x, .18, p.z, g); box(.06, 1.1, .5, mat.dark, p.x - .26, .05, p.z, g);
        for (const dz of [-.3, .3]) { const w = new THREE.Mesh(new THREE.CylinderGeometry(.17, .17, .06, 14).rotateX(Math.PI / 2), mat.dark); w.position.set(p.x - .12, .17, p.z + dz); g.add(w); } }
      const walk = (x0, y0, x1, y1) => { const a = P0(x0, y0), b = P0(x1, y1); box(Math.abs(b.x - a.x) + .08, .012, Math.abs(b.z - a.z) + .08, mat.green, (a.x + b.x) / 2, 0, (a.z + b.z) / 2, g).castShadow = false; };
      walk(-10.95, 7.0, -10.95, 12.85); walk(-12.0, 8.8, -12.0, 12.85);          // troli walkway beside the OK lane
      walk(9.0, -4.7, 9.0, 9.4); walk(10.4, -4.7, 10.4, 9.4);                      // east aisle
      // ruang ganti (east annex middle): lockers on the east wall, helmet shelf; shared with the seal tape station (its two machines
      // stand where the room's two sitting benches were, Jesse 2026-10-29), the way in from the door (y 2.0..3.4) kept clear
      for (let i = 0; i < 11; i++) { const p = P0(16.75, -.2 + i * .58); box(.5, 1.9, .55, i % 2 ? mat.locker : mat.locker2, p.x, 0, p.z, g); }
      { const p = P0(12.65, 5.4); box(.3, .05, 1.6, mat.steel, p.x, 1.3, p.z, g);
        for (let i = 0; i < 3; i++) { const h = new THREE.Mesh(new THREE.SphereGeometry(.15, 10, 6, 0, Math.PI * 2, 0, Math.PI / 2), mat.orange); h.position.copy(P0(12.65, 4.85 + i * .45)).setY(1.35); g.add(h); } }
      // kompresor room
      const tank = new THREE.Mesh(new THREE.CylinderGeometry(.55, .55, 2.6, 18).rotateZ(Math.PI / 2), mat.tank);
      tank.position.copy(B(15.0, -3.6, .85)); tank.castShadow = true; g.add(tank);
      for (const x of [14.1, 15.9]) { const p = B(x, -3.6, 0); box(.12, .35, .7, mat.dark, p.x, 0, p.z, g); }
      const u = B(13.3, -1.8, 0); box(1.1, 1.0, .9, mat.blue2, u.x, 0, u.z, g); box(.9, .12, .7, mat.dark, u.x, 1.0, u.z, g);
      const pp = B(13.9, -2.6, 0); box(.08, .08, 1.6, mat.steel, pp.x, 1.25, pp.z, g);
      for (let t = 0; t < 46; t++) {
        const x = R(-38, 38), z = R(-34, 30);
        if (x > -19.5 && x < 19.5 && z > -15 && z < 6) continue;
        if (z > 5.2 && z < 22) continue;                                          // dock apron + south road + truck turning room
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
        if (P.hang) {                                    // overhead paint chain: rail at 2.98, posts beside it
          for (let i = 1; i <= last; i++) {
            const a = P.p[i - 1], b = P.p[i], L = a.distanceTo(b), dir = b.clone().sub(a).normalize(), yaw = Math.atan2(dir.x, dir.z), side = V(dir.z, 0, -dir.x);
            put('ohrail', a.clone().add(b).multiplyScalar(.5).setY(2.98), yaw, .08, .08, L + .1);
            for (let s = 0; s <= L; s += 3.2) {
              if ((s < .5 && i > 1) || L - s < .5) continue;                     // no post at a corner, where the hanging cylinders swing past
              const p = a.clone().addScaledVector(dir, s);
              put('ohpost', p.clone().addScaledVector(side, .55).setY(1.55), yaw, .07, 3.1, .07);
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
      { // the afkir cage
        const c = CAGE;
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
      this.porter = {st: 'plat', t: 0, tick: 0, load: [], walk: null, d: 0, next: null, yaw: PARK.plat, pos: B(-11.45, 7.15, 0), fig: troli()};
    }
    buildStation(k) {
      const g = new THREE.Group(), s = ST[k], dir = STDIR[k];
      g.position.copy(STPOS[k]); g.rotation.y = Math.atan2(dir.x, dir.z);
      const local = (x, y) => B(x, y, 0).sub(STPOS[k]).applyAxisAngle(V(0, 1, 0), -g.rotation.y);   // plan point -> this station's frame
      const swap = Math.abs(Math.sin(g.rotation.y)) > .5;
      const P = (x, y, w, h, d, m, yb = 0) => { const p = local(x, y); return box(swap ? d : w, h, swap ? w : d, m, p.x, yb, p.z, g); };   // box at plan (x, y): w along plan x, d along plan y
      const rect = (x0, y0, x1, y1, h, m, yb = 0) => P((x0 + x1) / 2, (y0 + y1) / 2, Math.abs(x1 - x0), h, Math.abs(y1 - y0), m, yb);
      const PC = (x, y, r, h, m, yb = 0) => { const p = local(x, y); return cyl(r, h, m, p.x, yb, p.z, g); };
      const man = (x, y) => { const p = local(x, y); return person(g, p.x, p.z); };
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
      const bak = () => {                            // bak test (§5.6): water tank sunk in a floor pit round the chain, lift cradle at the stop, 6 plunger heads, gauge board at 8 kg/cm²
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
        for (let i = 0; i < 6; i++) { const z = (i - 3) * .3; box(.08, .5, .08, mat.steel, 0, 1.45, z, g); box(.07, .04, .07, mat.brass, 0, 1.41, z, g); }   // one over the stop; clear of a valve riding in (1.355)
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
      let top = 2.3;
      switch (s.key) {
        case 'bongkar':                              // an operator with a hand troli inside each door: unloading at masuk, loading at keluar (§7.2, §5.23)
          for (const [x, y] of [[-1.5, -4.5], [7.35, -4.45]]) { man(x, y); P(x + .45, y, .45, .04, .3, mat.steel); P(x + .45, y + .14, .45, 1.15, .04, mat.dark); }
          top = 2.9; break;
        case 'seleksi':                              // serial number scanned, initial weigh on a plate in the chain (Tabel 4.2 #2)
          box(.62, .04, .62, mat.steel, 0, BELT - .04, 0, g);
          P(.55, -3.7, .7, .76, .6, mat.steel); P(.5, -3.6, .3, .1, .26, mat.white, .76); P(.5, -3.86, .22, .12, .03, mat.screen, .8);
          P(.12, -3.15, .05, 1.3, .05, mat.dark); P(.02, -3.15, .25, .08, .08, mat.dark, 1.3);           // scanner post, head over the chain
          man(1.2, -3.7); top = 1.9; break;
        case 'evak': {                               // evacuation frame, manometer reads 0 (§7.4)
          top = frame(2.4);
          const m = new THREE.Mesh(new THREE.CylinderGeometry(.13, .13, .03, 20).rotateZ(Math.PI / 2), mat.white), p = local(-.92, -1.7);
          m.position.set(p.x, 1.45, p.z); g.add(m); break;
        }
        case 'leak': case 'leak2': top = bak(); break;
        case 'valve': top = valveMachine(); P(.6, 2.55, .8, .05, .2, mat.steel, .62); break;              // chute: the valve goes to the Test Valve Awal bench
        case 'vtest': {                              // valve tester (§5.9): water tub, 6 sockets at 12 kg/cm², VALVE TESTER plate, OK and AFKIR crates (§7.7)
          P(1.6, 2.8, 1.2, .78, .6, mat.steel); P(1.6, 2.8, .95, .16, .42, mat.tank, .78);
          const w = new THREE.Mesh(new THREE.PlaneGeometry(.9, .38), mat.water), p = local(1.6, 2.8); w.rotation.x = -Math.PI / 2; w.position.set(p.x, .95, p.z); g.add(w);
          for (let i = 0; i < 6; i++) PC(1.25 + i * .14, 2.8, .025, .12, mat.brass, .82);
          P(1.6, 3.06, .5, .1, .02, mat.white, .96);                                  // VALVE TESTER plate
          P(2.12, 3.0, .04, .45, .04, mat.dark, .78); P(2.12, 2.97, .16, .16, .03, mat.white, 1.2);   // 12 kg/cm² gauge
          P(2.6, 3.05, .4, .3, .35, mat.green); P(2.6, 2.55, .4, .3, .35, mat.red);   // OK / AFKIR crates
          man(1.6, 2.2); top = 1.7; break;
        }
        case 'press': box(.7, 1.7, .8, mat.dkgreen, .8, 0, 0, g); box(.5, .35, .55, mat.dkgreen, .42, 1.3, 0, g); box(.1, .45, .1, mat.steel, .12, .95, 0, g); top = 2.1; break;
        case 'hydro': {                              // hydrostatic tester (§5.10): 8 heads at 0.34 m, burettes, guard panel; operator behind it, ear plugs (§7.9)
          for (const y of [4.55, 7.45]) for (const x of [-.85, .05]) P(x, y, .1, 2.45, .1, mat.hydro);
          for (const x of [-.85, .05]) for (const h of [1.5, 2.38]) P(x, 6.0, .1, .1, 3.0, mat.hydro, h);
          P(-.4, 6.0, .1, .1, 3.0, mat.hydro, 1.95); for (const y of [4.55, 7.45]) P(-.4, y, .9, .1, .1, mat.hydro, 2.38);   // head beam over the line
          for (let i = 0; i < 8; i++) {
            const y = 6.0 + (i - 4) * .34;                                                        // head 4 sits over the stop
            P(-.4, y, .08, .66, .08, mat.steel, 1.29); P(-.4, y, .07, .04, .07, mat.brass, 1.25);
            P(-.85, y, .05, .63, .05, mat.glass, 1.75); P(-.85, y, .07, .07, .07, mat.amber, 1.6);   // burette under the top rail, lamp on the lower rail
          }
          P(.32, 6.0, .04, 1.9, 2.9, mat.guard); P(.32, 6.0, .06, .06, 2.9, mat.meter, 1.9);       // guard panel between the heads and the operator
          man(.85, 6.0);
          P(1.1, 6.95, .5, .9, .45, mat.blue2); P(1.1, 6.95, .4, .03, .3, mat.screen, .9);         // audit kit console
          P(.75, 7.65, .08, 2.4, .08, mat.dark); P(.6, 7.65, .36, .2, .2, mat.dark, 2.35);         // CAM 1 over the line
          { const led = new THREE.Mesh(new THREE.SphereGeometry(.05, 8, 6), mat.camLed), p = local(.42, 7.65); led.position.set(p.x, 2.48, p.z); g.add(led); }
          top = 2.75; break;
        }
        case 'blast': {                              // enclosed through-feed sandblaster (§5.2): line A in at the east face, out at the west; collector north
          P(-5.6, 8.0, 2.6, 2.7, 2.2, mat.dkgreen); P(-5.6, 8.0, 1.6, .8, 1.3, mat.dkgreen, 2.7);
          for (const x of [-4.28, -6.92]) P(x, 8.0, .04, .85, .75, mat.dark, .3);                  // feed openings
          PC(-5.0, 9.62, .45, 3.0, M('#7f8784', {metalness: .4})); P(-5.0, 9.35, .3, .3, .5, mat.steel, 2.35);
          P(-6.4, 6.75, .5, 1.2, .3, mat.white); P(-6.4, 6.59, .24, .3, .02, mat.screen, .85);       // control panel, south face, clear of the cage
          man(-3.9, 7.3);                             // caps the neck rings and loads (§7.10)
          top = 3.9; break;
        }
        case 'ut': man(-7.6, 7.3); P(-7.6, 7.55, .18, .1, .12, mat.meter, .95); top = 1.7; break;   // ultrasonic gauge, 4 points on body and heads (§7.11)
        case 'dalam':                                // gooseneck torch / inspection camera over the line + monitor (§7.12, §5.15)
          man(-8.6, 7.3); P(-8.25, 7.25, .05, 1.1, .05, mat.dark); P(-8.25, 7.25, .32, .22, .04, mat.screen, 1.1);
          P(-8.75, 8.45, .04, 1.3, .04, mat.dark); P(-8.75, 8.27, .04, .04, .4, mat.dark, 1.3); top = 1.7; break;
        case 'pas':                                  // PERTA PAS weighing + camera machine; the outlet to the spine faces south
          box(.3, 1.75, 1.4, mat.white, -.66, 0, 0, g);
          for (const z of [-.525, .525]) box(.3, 1.75, .35, mat.white, .66, 0, z, g);
          box(.3, .35, .7, mat.white, .66, 1.4, 0, g);
          box(1.62, .32, 1.44, mat.blue, 0, 1.75, 0, g); box(1.0, .05, .9, mat.blue2, 0, BELT - .1, 0, g);
          box(.3, .18, .18, mat.dark, 0, 2.07, .45, g);
          { const led = new THREE.Mesh(new THREE.SphereGeometry(.05, 8, 6), mat.camLed); led.position.set(.16, 2.2, .45); g.add(led); }
          box(.06, 1.35, .06, mat.dark, -.95, 0, 0, g); box(.06, .45, .6, mat.screen, -.92, 1.35, 0, g);
          top = 2.5; break;
        case 'las':                                  // gudang · ruang las: pallet in, two weld tables, pallet out; cylinders come and go by troli
          for (const t of GD.tables) {
            const p = local(-15.9, -t.z), q = t.clone().sub(STPOS[k]);
            box(1.0, .76, .7, mat.steel, q.x, 0, q.z, g); person(g, p.x, p.z);
            const u = local(-16.55, -t.z + .5); box(.4, .45, .5, mat.blue2, u.x, 0, u.z, g);
            const bt = new THREE.Mesh(new THREE.CylinderGeometry(.11, .11, 1.3, 10), M('#1f4f99')); const bp = local(-16.75, -t.z - .4); bt.position.set(bp.x, .65, bp.z); g.add(bt);
          }
          for (const ctr of [GD.antre, GD.siap]) { const q = ctr.clone().sub(STPOS[k]); box(2.0, .12, 1.5, mat.bench, q.x, 0, q.z, g); }
          for (let i = 0; i < 6; i++) { const p = local(-16.4 + (i % 3) * .14, 10.6 + Math.floor(i / 3) * .14); box(.11, .01, .11, mat.steel, p.x, 0, p.z, g); }
          top = 2.2; break;
        case 'stamp':                                // manual stamping (§5.13): anvil and punches on a bench beside the OK lane; +5 years (§7.15)
          P(-9.75, 10.75, .8, .78, .5, mat.bench); P(-9.75, 10.75, .22, .14, .14, mat.dark, .78);
          for (let i = 0; i < 4; i++) P(-10.0 + i * .06, 10.6, .02, .1, .02, mat.steel, .78);
          man(-9.0, 10.8); top = 1.8; break;
        case 'cat': {                                // paint booth on the north side, the chain runs east through it (§5.3); sablon at the chain drop (§7.17)
          // 3/4 width, flush right against the east wall (x -6.1..12.05); the west end wall leaves a gap where the chain comes in
          rect(-6.1, 12.5, 12.05, 12.7, 2.8, mat.booth);
          rect(-5.6, 12.38, 11.55, 12.46, 2.2, mat.water, .5);                        // tirai air: water sheet down the back wall
          rect(-5.6, 12.1, 11.55, 12.5, .5, mat.tank); rect(-5.55, 12.14, 11.5, 12.46, .02, mat.water, .46);   // trough it runs into
          rect(11.95, 10.2, 12.05, 12.7, 3.0, mat.booth);
          rect(-6.15, 10.2, -6.05, 11.4, 3.0, mat.booth); rect(-6.15, 12.6, -6.05, 12.7, 3.0, mat.booth); rect(-6.15, 11.4, -6.05, 12.6, .3, mat.booth, 3.0);
          rect(-6.1, 10.15, 12.05, 10.25, .9, mat.booth); rect(-6.1, 10.15, 12.05, 10.25, .12, mat.booth, 3.3);
          const roof = rect(-6.1, 10.2, 12.05, 12.7, .05, mat.canopy, 3.35); roof.castShadow = false;
          man(2.6, 11.45); P(2.9, 11.45, .3, .08, .08, mat.dark, 1.0);               // 1 sprayer between the rails
          man(-6.6, 10.9);                                                            // hooks cylinders from the OK lane onto the chain
          for (let x = -4.4; x <= 10; x += 3.6) PC(x, 12.0, .18, .9, mat.steel, 3.35);   // exhaust stacks
          for (const x of [7.4, 7.95, 8.5]) { PC(x, 9.75, .23, .72, mat.b3); PC(x, 9.75, .25, .06, mat.lid, .72); }   // B3 waste: red lidded bins (§9.1 p.78)
          P(5.2, 9.3, .55, .85, .5, mat.bench); P(5.2, 9.3, .45, .03, .4, mat.dark, .85);   // sablon spot at the chain drop: screen-print table, neck ring red
          man(4.6, 9.05);                                                             // sablon; also lifts them off the hook
          top = 3.9; break;
        }
        case 'seal': {                               // seal tape on tapered valves (§7.18), in the ruang ganti: 2 small bench machines as at PT Sumedang Indah
          const cab = M('#2b2f38'), tape = M('#1f6fe0');
          for (const y of [1.0, 4.8]) {                // where the room's benches were, either side of the way in from the door
            const b = local(14.6, y);
            box(1.2, .78, .7, mat.steel, b.x, 0, b.z, g);                                  // bench
            box(.6, .5, .5, cab, b.x - .1, .78, b.z, g);                                   // machine cabinet
            box(.3, .22, .03, mat.screen, b.x - .1, 1.05, b.z + .27, g);                   // touchscreen on the operator's (south) side
            for (let i = 0; i < 3; i++) cyl(.07, .05, tape, b.x + .42 - i * .12, .785, b.z + .22, g);   // PTFE spools
            for (let i = 0; i < 4; i++) cyl(.028, .08, mat.brass, b.x - .45 + i * .07, .78, b.z + .2, g);   // valves from the vtest OK crate
            man(14.6, y - .85).rotation.y = Math.PI / 2;                                   // faces north, at the machine
          }
          top = 2.0; break;
        }
        case 'pasang':                               // second valve fitting machine, torque readout 11 Nm (Tabel 4.2 #19); its valves come seal-taped (station 'seal')
          top = valveMachine(); box(.05, .22, .32, mat.screen, -.64, 1.55, 0, g); break;
        case 'akhir': {                              // inline scale with LCD (Tabel 4.2 #21) + coating thickness check by an operator beside the run (#22)
          box(.62, .04, .62, mat.steel, 0, BELT - .04, 0, g);
          box(.06, 1.15, .06, mat.dark, -.55, 0, 0, g); box(.08, .22, .34, mat.dark, -.55, 1.15, 0, g);
          const l = new THREE.Mesh(new THREE.SphereGeometry(.07, 10, 8), mat.okLamp); l.position.set(-.55, 1.48, 0); g.add(l);
          P(5.2, -2.45, .35, .9, .35, mat.white); P(5.2, -2.45, .12, .18, .06, mat.meter, .9); man(5.75, -2.35);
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
        s: 'move', route: [{p: 'A', from: 0, to: PATHS.A.len}], leg: 0, d: 0, si: 0, next: K.seleksi, wait: 0, log: [], pos: V(0, 0, 0), slot, spin: R(0, 6.28),
      };
      this.slots[slot] = c; this.cyl.push(c); return c;
    }
    free(c) { this.slots[c.slot] = null; [this.inst, this.valve, this.ring].forEach(m => m.setMatrixAt(c.slot, C_HIDE)); this.cyl.splice(this.cyl.indexOf(c), 1); }
    log(c, k, t = clock(), bump = true) {
      const h = hasil(c, k); c.log[k] = {t, h};
      this.hist[k].unshift({id: c.id, t, h}); this.hist[k].length = Math.min(this.hist[k].length, 5); if (bump) this.count[k]++;
    }
    passes(c, k) { const n = plates(c.w0); return k !== K.las || (n > 0 && n <= 4); }   // stations that leave a log line for this cylinder
    route(pn, d) { return [{p: pn, from: d, to: PATHS[pn].len, end: END[pn]}, ...(pn === 'C' ? [{p: 'F', from: 0, to: PATHS.F.len, end: 'truck'}] : [])]; }
    place(c, pn, d) { c.route = this.route(pn, d); c.leg = 0; c.d = d; c.si = firstStop(pn, d); c.next = this.nextStop(c); }
    nextStop(c) {                                  // the next numbered stop on the cylinder's route, else the station its route ends at
      for (let i = c.leg; i < c.route.length; i++) {
        const L = c.route[i], st = PATHS[L.p].stops.find((s, j) => typeof s.k === 'number' && (i > c.leg ? s.d >= L.from - 1e-6 : j >= c.si) && s.d <= L.to + 1e-6);
        if (st) return st.k;
      }
      return {pickup: K.las, hook: K.cat}[c.route[c.route.length - 1].end] ?? ST.length;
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
      for (const pn of ['F', 'C', 'OK', 'A']) {
        const P = PATHS[pn], ds = [];
        for (let d = .6; d < P.len - .6; d += GAP * R(1.7, 3.2)) ds.push(d);
        for (const d of ds.reverse()) {
          const next = this.nextStop({route: this.route(pn, d), leg: 0, si: firstStop(pn, d)});
          const c = this.newCyl(pn !== 'A' || next > K.leak); this.place(c, pn, d);
          c.sablon = pn === 'F'; back(c, next); c.blasted = next > K.blast; c.painted = next > K.cat; c.welded = plates(c.w0) > 0 && next > K.las;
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
      // ponytail: the cage shows its last 7 in fixed slots; the oldest is carted off (scrap) instead of a scrap-forklift run
      const i = this.cageN++ % CAGE_XY.length, old = this.cage[i];
      if (old) { old.s = 'scrap'; this.free(old); }
      this.cage[i] = c; c.pos.copy(B(...CAGE_XY[i], 0));
    }
    clear(pn, d, self) { return !this.cyl.some(o => o !== self && o.s === 'move' && o.route[o.leg].p === pn && Math.abs(o.d - d) < GAP); }
    arrive(c, st) {
      if (st.k === 'unhook') {                     // sablon + red neck ring at the chain drop, then off the hook: the booth's line for this cylinder gets them
        c.wait = .7; c.sablon = true;
        const e = c.log[K.cat] ||= {t: clock()}, r = this.hist[K.cat].find(r => r.id === c.id && r.t === e.t);
        e.h = hasil(c, K.cat); if (r) r.h = e.h; return;
      }
      const k = st.k, key = ST[k].key;
      if (key === 'pasang' && !c.log[K.seal]) { this.log(c, K.seal); this.sealT = 1.2; }   // its valve comes from the seal tape benches (ruang ganti)
      c.at = k; c.wait = ST[k].dwell; this.log(c, k);
      if (key === 'valve') this.bench.q.push(c);                          // its valve goes to the Test Valve Awal bench (benchStep)
      else if (key === 'hydro' && c.exp > 10) { this.hydroAfkir++; this.afkirLive++; c.after = () => this.place(c, 'afkirH', 0); }   // straight off at the hydro station
      else if (key === 'blast') c.blasted = true;
      else if (key === 'pas') {                                           // PAS sorts by plates: OK -> stamping, PLAT -> troli to gudang las, AFKIR -> cage
        const S = PATHS.S, lane = laneOf(c.w0); this.lanes[lane]++;
        if (lane === 'AFKIR') this.afkirLive++;
        c.route = [{p: 'A', from: c.d, to: PATHS.A.len},
          ...(lane === 'OK' ? [{p: 'OK', from: 0, to: PATHS.OK.len, end: 'hook'}]
            : lane === 'PLAT' ? [{p: 'S', from: 0, to: S.dOf(-9.9, 6.6)}, {p: 'PLAT', from: 0, to: PATHS.PLAT.len, end: 'pickup'}]
            : [{p: 'S', from: 0, to: S.len}, {p: 'afkirP', from: 0, to: PATHS.afkirP.len, end: 'cage'}])];
        c.leg = 0;
      } else if (key === 'cat') c.painted = true;
      c.next = this.nextStop(c);
    }
    legEnd(c) {
      const leg = c.route[c.leg], nx = c.route[c.leg + 1];
      if (leg.end === 'pickup' || leg.end === 'hook') return;             // waits at the lane end for the troli / the painter
      // the sorter spine only takes the next cylinder when its first 1.8 m are empty, so nothing ever waits inside the PAS on top of another
      if (nx) { if (this.clear(nx.p, nx.p === 'S' ? GAP : nx.from, c)) { c.leg++; c.d = nx.from; c.si = firstStop(nx.p, nx.from); } return; }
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
      // a painter hooks the front cylinder of the OK lane onto the chain whenever there is a gap
      this.hookT -= dt * this.speed;
      if (this.hookT <= 0 && this.clear('C', 0)) {
        const c = this.cyl.find(c => c.s === 'move' && c.route[c.leg].p === 'OK' && c.d >= PATHS.OK.len - 1e-3);
        if (c) { this.place(c, 'C', 0); this.hookT = .3; }
      }
      for (const k of DIP) this.cradle[k].position.y = 0;
      for (const c of this.cyl) {
        let hang = false;
        if (c.s === 'move') {
          const pn = c.route[c.leg].p, P = PATHS[pn], at = c.wait > 0 && P.stops[c.si - 1]?.k;
          P.at(c.d, c.pos); hang = pn === 'C';
          const dip = DIP.has(at) ? dipOf(at, c.wait) : 0;
          c.pos.y = (hang ? HANG_Y : BELT) - dip; if (dip) this.cradle[at].position.y = -dip;
        }
        // hand-offs (lane -> troli -> pallet/table, hook on/off the chain, pallet re-slots) move c.pos in one step: the drawn position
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
        this.valve.setMatrixAt(c.slot, !c.log[K.valve] || c.log[K.pasang] ? dummy.matrix : C_HIDE);   // off at Pelepasan Valve, back on at Pasangan Valve
        this.ring.setMatrixAt(c.slot, c.sablon ? dummy.matrix : C_HIDE);
        this.inst.setColorAt(c.slot, c.s === 'cage' || (c.s === 'move' && c.route[c.leg].p.startsWith('afkir')) ? C_AFKIR : c.painted ? C_NEW : c.blasted ? C_BARE : C_OLD);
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
    benchStep(dt) {                               // Test Valve Awal: valves taken off at Pelepasan Valve are tested one at a time; the cylinder rides on without its valve
      const b = this.bench;
      if (ST[K.vtest].down) return;
      if (!b.cur && b.q.length) b.cur = {c: b.q.shift(), t: ST[K.vtest].dwell};
      if (b.cur && (b.cur.t -= dt * this.speed) <= 0) { this.log(b.cur.c, K.vtest); b.cur = null; }
    }
    get done() { return this.base + this.doneLive; }
    get afkir() { return this.hydroAfkir + this.lanes.AFKIR; }        // hydro rejects + the PAS afkir lane
    get passRate() { return 100 * this.done / (this.done + this.afkir); }
    processed(k) { return k === K.pas ? Object.values(this.lanes).reduce((a, b) => a + b) : this.seedCount[k] + this.count[k]; }
    stationState(k) {
      const key = ST[k].key;
      if (key === 'bongkar') { const t = this.trucks[0], dock = t.st === 'dock'; return {busy: dock && t.n > 0, cur: null, queue: dock ? t.n : 0}; }
      if (key === 'vtest') return {busy: !!this.bench.cur, cur: this.bench.cur?.c, queue: this.bench.q.length};
      if (key === 'seal') return {busy: this.sealT > 0, cur: null, queue: 0};
      if (key === 'las') {
        const t = this.gd.tables.filter(Boolean);
        return {busy: !!t.length, cur: t[0], queue: this.gd.antre.length + this.porter.load.filter(c => !c.welded && plates(c.w0) > 0).length + this.cyl.filter(c => c.s === 'move' && c.route[c.leg].p === 'PLAT').length};
      }
      const mv = this.cyl.filter(c => c.s === 'move'), line = lineOf(k);
      let cur = mv.find(c => c.wait > 0 && PATHS[c.route[c.leg].p].stops[c.si - 1]?.k === k), held = false;   // the stop it is actually standing at
      if (!cur && k === K.pas) { cur = mv.find(c => c.route[c.leg].p === 'A' && c.d >= PATHS.A.len - 1e-6); held = !!cur; }   // weighed, waiting for the sorter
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
  const SITE_OFF = V(-30, 36, 41), INTRO_OFF = V(-60, 110, 130), CENTER = V(-3, 0, -8);   // centre biased left: in Desk the side panel is on the left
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
    label('✕', '#ffd0d0', 'Afkir', CAGE.clone().setY(1.9), `Satu kandang afkir: jalur dari ${ST[K.hydro].n} (pengembangan > 10 %) dan jalur dari ${ST[K.pas].n} (butuh > 4 plat) berakhir di sini`);
    label('⇶', '#dbe7fb', 'Sortir PAS · OK · PLAT · AFKIR', B(-9.3, 6.6, 1.3), 'PAS memilah: OK → stamping; PLAT (1–4 plat) → troli ke gudang las, lalu kembali ke jalur OK; AFKIR (> 4 plat) → kandang');
    label('▦', '#f6c3b3', 'Gudang · Las', B(-14.7, 11.5, 1.6), 'Gudang (ruang las): tabung jalur PLAT datang dengan troli, plat balancer dilas juru las bersertifikat, lalu troli membawanya ke jalur OK');
    label('⤓', COL.manual, 'Turun gantungan', UNHOOK.clone().setY(1.9), `Tabung diturunkan dari konveyor gantung (cat) ke konveyor lantai menuju ${ST[K.pasang].n} (stasiun ${K.pasang})`);
    label('✎', COL.manual, 'Sablon · neck ring merah', B(5.2, 9.3, 1.6), `Sablon logo PERTAMINA dan inisial BPT, neck ring dicat merah (bagian dari stasiun ${K.cat})`);
    label('⚙', '#f6e7a6', 'Kompresor', B(15.0, -2.6, 1.9), 'Ruang kompresor: udara tekan untuk mesin uji dan konveyor');
    label('⌂', '#e3e9f2', 'Ruang Ganti', B(14.7, 6.0, 2.3), `Ruang ganti operator: loker, rak helm; juga ${ST[K.seal].n} (stasiun ${K.seal})`);
    label('↓', '#dbe7fb', 'Masuk · dari SPBE', B(-.4, -5, 1.7), `Pintu masuk: tabung dibongkar dari truk SPBE dengan troli ke lini A (stasiun ${K.bongkar})`);
    label('↑', '#dbe7fb', 'Keluar · ke SPBE', B(6.4, -5, 1.7), `Pintu keluar: tabung lolos penimbangan akhir dimuat ke truk (stasiun ${K.bongkar})`);
    s.trucks.forEach(t => { const tv = V(0, 0, 0); t.pin = pin(`<span class="n" style="background:#dbe7fb">⛟</span><span class="t">${t.out ? 'Truk keluar' : 'Truk masuk'} · ${t.plate}</span>`, '', () => tv.copy(t.g.position).setY(3.3), () => select({type: 'truck', t})); t.pin.truck = t; });
  }
  const tmpV = V(0, 0, 0), placed = [], PIN = {[K.cat]: B(9, 11.45, 0)};   // the booth's pin sits over its east half, off the chain hook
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
    if (s?.type === 'station') flyTo(PIN[s.k] ?? STPOS[s.k], s.k === K.las ? V(-8, 12, 13) : V(-9, 10, 12), 1.1);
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
    <div class="chips"><span class="chip ok">Operasional</span><span class="chip">${ST.filter(x => !x.gone && x.auto).length} auto · ${ST.filter(x => !x.gone && !x.auto).length} manual</span><span class="chip rec">${ST.filter(x => x.cam).length} kamera audit</span><span class="chip">Produksi · Gudang las · Kompresor</span>${data ? `<span class="chip">Data PERTA PAS · ${esc(data.date_label)}</span>` : ''}</div>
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
  const heldAtPas = c => c.s === 'move' && c.route[c.leg].p === 'A' && c.d >= PATHS.A.len - 1e-6 && !(c.wait > 0);
  const atUnhook = c => c.s === 'move' && c.wait > 0 && PATHS[c.route[c.leg].p].stops[c.si - 1]?.k === 'unhook';
  const atSt = c => heldAtPas(c) ? K.pas : Math.min(ST.length - 1, Math.max(1, c.wait > 0 && c.at ? c.at : c.next));
  function where(c) {
    const p = pathOf(c);
    if (p === 'cage') return 'Kandang afkir';
    if (c.s === 'scrap') return 'Diangkut dari kandang afkir';
    if (atUnhook(c)) return 'Turun gantungan';
    if (heldAtPas(c)) return `${ST[K.pas].n} · tunggu sortir`;
    if (c.s === 'load') return 'Dimuat ke truk';
    if (c.s === 'carry') return c.welded ? 'Troli → jalur OK (stamping)' : 'Troli → gudang las';
    if (c.s === 'gudang') return {antre: 'Gudang las · antre', las: 'Gudang las · dilas', siap: 'Gudang las · tunggu troli'}[c.g];
    if (p.startsWith('afkir')) return 'Ke kandang afkir';
    if (p === 'S') return 'Sortir PAS';
    if (p === 'PLAT') return 'Jalur PLAT · tunggu troli';
    if (p === 'OK' && c.d >= PATHS.OK.len - 1e-3) return 'Booth cat · tunggu digantung';
    return esc(ST[atSt(c)].n);
  }
  function cylStatus(c) {
    if (c.s === 'cage' || c.s === 'scrap') return `<span class="chip bad">Afkir · ${c.reason}</span>`;
    if (c.s === 'gone' || c.s === 'load') return `<span class="chip ok">Selesai · dimuat ke truk</span>`;
    const w = where(c);
    if (pathOf(c).startsWith('afkir')) return `<span class="chip warn">${w}</span>`;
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
    <div class="row"><span>Dok</span><span>${t.out ? 'Dok keluar · selatan kanan' : 'Dok masuk · selatan kiri'}</span></div>`;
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
  $('plan').onclick = () => { flyTo(V(5.6, 0, -4), V(0, 64, .01), 1.4); };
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
