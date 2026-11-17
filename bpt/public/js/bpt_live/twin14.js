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
  const laneOf = g => { const n = plates(g); return n > 4 ? 'AFKIR' : n <= 0 ? 'OK' : 'T' + n; };
  console.assert(plates(4930) === 1 && plates(4960) === 0 && plates(4950) === 0 && plates(4940) === 1 && plates(4760) === 4 && plates(4750) === 5, 'plates');
  console.assert(afkirReason({w0: 4740, exp: 2}) && afkirReason({w0: 4900, exp: 10.5}) && !afkirReason({w0: 4880, exp: 3}), 'afkir');
  console.assert(lolos(finalW({w0: 4880})) && lolos(finalW({w0: 4760})) && lolos(finalW({w0: 5040})) && !lolos(5060), 'lolos');

  // ---------- seeded sample data ----------
  let seed = opts.seed ?? 20261013;
  const rng = () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const R = (a, b) => a + rng() * (b - a);
  const q10 = g => Math.round(g / 10) * 10;                        // scales read in 10 g steps, so the kg shown is exactly what the rule used
  const W_LO = 4760, W_HI = 5040;                                  // passing cylinders weigh 4,76–5,04 kg: every PAS lane T1–T4 and OK gets traffic
  const sampled = c => +c.id.slice(-4) % 20 === 0;                 // tebal cat measures 1 in 20
  function laneShares() {                                          // share of each PAS lane over the passing weights, so seeded and live lanes agree
    const sh = {T1: 0, T2: 0, T3: 0, T4: 0, OK: 0}; let n = 0;
    for (let g = W_LO; g <= W_HI; g += 10, n++) sh[laneOf(g)]++;
    for (const k in sh) sh[k] /= n; return sh;
  }
  const kg = g => (g / 1000).toFixed(2).replace('.', ',');
  const pct = x => x.toFixed(1).replace('.', ',');
  const mm = um => (um / 1000).toFixed(3).replace('.', ',');
  const DUE = (d => `${String(d.getMonth() + 1).padStart(2, '0')}/${d.getFullYear() + 5}`)(new Date());   // stamping: masa uji +5 years
  const num = n => Math.round(n).toLocaleString('id-ID');
  const clock = (d = new Date()) => d.toLocaleTimeString('id-ID', {hour12: false}).replace(/\./g, ':');

  const PLANT = {code: 'SMD', name: 'PT Sumedang Indah', area: 'Kab. Sumedang, Jawa Barat', plate: 'Z', base: 1412, speed: 1.0};
  let DAY_TARGET = 2000, OPERATORS = 13;

  // PT Sumedang Indah's own line, in its process order (Jesse 2026-10-21; the ERP's Jejak Proses numbers its steps the same).
  // 18 stations since 2026-10-29: Stamping (7), Tebal Plat (12), Cek Bagian Dalam (13) and Pasang Katup (15) added on the paths the
  // cylinders already took; no Seleksi station, Cek Berat does the seleksi. Figures follow Panduan BPT 2025 (a guide, not a layout).
  // Index = station number. key: stable role id (Workstation.bpt_kunci, the same keys as the default twin's); xy: plan point;
  // path: the conveyor it stands on (none = off the line); pinXY: where its pin stands, when not over the stop.
  const ST = [
    {gone: true},                                                    // no station 0; kept so index = station number
    {key: 'evak', n: 'Pengosongan Gas', auto: true, src: 'Rak purging · sensor tekanan', dwell: .9, xy: [-.4, -1.7], path: 'A'},
    {key: 'leak', n: 'Uji Kebocoran', auto: true, src: 'Rangka uji bocor 2 jalur · sensor (= stasiun 16)', dwell: .8, xy: [-.4, .9], path: 'A'},
    {key: 'hydro', n: 'Uji Hidrostatik', auto: true, src: 'Kit audit S1 · CAM 1', dwell: 1.4, cam: 'CAM 1', xy: [-.4, 3.5], path: 'A'},
    {key: 'press', n: 'Cek Fisik', auto: true, src: 'Press straightener · kamera', dwell: .7, xy: [-.4, 5.2], path: 'A'},
    {key: 'pas', n: 'Cek Berat', auto: true, src: 'PERTA PAS · CAM 2 · timbangan', dwell: .8, cam: 'CAM 2', xy: [-.4, 6.4], path: 'A'},
    {key: 'las', n: 'Plat + Las', auto: false, src: 'Gudang las · 2 operator las + 1 operator troli', dwell: 1, xy: [-14.6, 8.6]},
    {key: 'stamp', n: 'Stamping', auto: false, src: 'Meja stamping · 1 operator', dwell: .6, xy: [-4.55, 5.0], path: 'L2'},
    {key: 'valve', n: 'Lepas Katup', auto: true, src: 'Mesin lepas katup', dwell: .7, xy: [-5.5, 5.0], path: 'L2'},
    {key: 'vtest', n: 'Uji Katup', auto: true, src: 'Bangku uji katup', dwell: .7, xy: [-7.4, 5.0], path: 'L2'},
    {key: 'seal', n: 'Seal Tape Katup', auto: false, src: '2 mesin seal tape · 2 operator keliling', dwell: .6, xy: [-10.2, 11.4]},
    {key: 'blast', n: 'Sandblast', auto: false, src: 'Shot blasting · 1 operator mesin', dwell: 1.4, xy: [-10.3, 5.0], path: 'L2'},
    {key: 'ut', n: 'Tebal Plat', auto: false, src: 'Metal thickness gauge (ultrasonik) · 1 operator', dwell: .6, xy: [-7.6, 10.75], path: 'I', pinXY: [-8.5, 10.75]},
    {key: 'dalam', n: 'Cek Bagian Dalam', auto: false, src: 'Senter fleksibel · kamera inspeksi · 1 operator', dwell: .6, xy: [-7.6, 11.75], path: 'I', pinXY: [-6.8, 11.75]},
    {key: 'cat', n: 'Cat Ulang', auto: false, src: 'Booth cat · 2 operator (1 gantung, 1 semprot)', dwell: 1.4, xy: [2.6, 12.0], path: 'C'},
    {key: 'pasang', n: 'Pasang Katup', auto: true, src: 'Mesin pasang katup · torsi meter', dwell: .8, xy: [.8, 2.45], path: 'C'},
    {key: 'leak2', n: 'Uji Kebocoran Ulang', auto: true, src: 'Rangka uji bocor 2 jalur · sensor (= stasiun 2)', dwell: .8, xy: [.8, .9], path: 'C'},
    {key: 'tebalcat', n: 'Tebal Cat', auto: false, src: 'Alat ukur tebal cat', dwell: .6, xy: [3.4, -3.0], path: 'C'},
    {key: 'akhir', n: 'Timbang Akhir', auto: false, src: 'Timbangan inline · muat ke truk oleh operator keliling', dwell: .8, xy: [6.4, -4.2], path: 'C'},
  ];
  const K = Object.fromEntries(ST.flatMap((s, i) => s.key ? [[s.key, i]] : []));   // role -> station number
  console.assert(ST.length === 19 && Object.keys(K).length === 18, '18 stations');
  const PARAMS = {
    leak: [['Mesin', `Sama dengan stasiun ${K.leak2} · jalur 1 (masuk)`], ['Sumber data', 'Rangka uji bocor · sensor']],
    seal: [['Mesin', '2 mesin seal tape katup (meja kecil)'], ['Operator', '2 · juga bantu penerimaan & muat truk']],
    leak2: [['Mesin', `Sama dengan stasiun ${K.leak} · jalur 2 (setelah cat)`], ['Sumber data', 'Rangka uji bocor · sensor']],
    hydro: [['Tekanan uji', '18,6 kg/cm²'], ['Tahan', '30 detik'], ['Batas pengembangan', '10% (P2 ÷ P1)'], ['Gagal uji', 'Afkir → kandang (jalur sendiri)'], ['Bukti', 'CAM 1 · foto per tabung']],
    pas: [['Seleksi', 'Nomor seri + timbang awal (§7.3)'], ['Target berat', '5,00 kg'], ['Plat penyeimbang', '0,05 kg · maks 4'], ['Jalur keluar', 'T1–T4 + OK → troli · AFKIR → kandang'], ['Bukti', 'CAM 2 · foto timbangan']],
    las: [['Lokasi', 'Gudang · ruang las'], ['Angkut', 'Operator + troli, masuk & keluar'], ['Rumus plat', '⌊(5,00 − berat) ÷ 0,05⌋ · 0 jika ≥ 4,95 kg']],
    stamp: [['Masa uji', '+5 tahun dari stempel terakhir (§7.15)']],
    ut: [['Alat', 'Metal thickness gauge ultrasonik'], ['Minimum 3 kg', '1,905 mm (Tabel 7.2)']],
    dalam: [['Alat', 'Senter fleksibel · kamera inspeksi']],
    pasang: [['Torsi', '11 Nm (Tabel 4.2 #19)'], ['Katup', `Sudah diseal tape di stasiun ${K.seal}`]],
    tebalcat: [['Sampling', '1 dari 20 tabung'], ['Minimum', '≥ 40 µm (Tabel 4.2 #16)']],
    akhir: [['Rentang lolos', '4,95–5,05 kg'], ['Retest berikutnya', '+5 tahun']],
  };
  const HASIL = {                                                  // the log line each station writes
    evak: () => 'Sisa 0,0 bar',
    leak: () => 'Tanpa bocor',
    hydro: c => `18,6 kg/cm² · 30 dtk · P2/P1 ${pct(c.exp)}%${c.exp > 10 ? ' · gagal' : ''}`,
    press: () => 'Tanpa penyok',
    pas: (c, p) => plates(c.w0) > 4 ? `${kg(c.w0)} kg → afkir` : `${kg(c.w0)} kg → ${p ? 'jalur T' + p : 'jalur OK'}`,
    las: (c, p) => p ? `${p} plat · ${kg(finalW(c))} kg` : 'Tidak perlu plat · jalur OK',
    stamp: () => `Masa uji s.d. ${DUE}`,
    valve: () => 'Katup dilepas',
    vtest: () => 'Katup rapat',
    seal: () => 'Katup diseal tape',
    blast: () => 'Siklus selesai',
    ut: c => `min ${mm(c.tp)} mm (≥ 1,905)`,
    dalam: () => 'Bersih',
    cat: () => 'Selesai',
    pasang: () => 'Torsi 11 Nm',
    leak2: () => 'Tanpa bocor',
    tebalcat: c => `${c.thick} µm (≥ 40)`,
    akhir: c => `${kg(finalW(c))} kg (4,95–5,05)`,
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

  const hasil = (c, k) => HASIL[ST[k].key](c, Math.max(0, plates(c.w0)));

  // ---------- three.js basics ----------
  const canvas = byId('c');
  let renderer;
  try { renderer = new THREE.WebGLRenderer({canvas, antialias: true}); }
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
    orange: M('#f08a24'), skin: M('#e7c3a0'), slab: M('#f3f6fb'), ground: M('#e2e8f3'), pad: M('#ebf0f8'), road: M('#d0d8e6'),
    tree: M('#8fd3a5', {flatShading: true}), trunk: M('#c2ab8f'), red: M('#e5262b'), redT: new THREE.MeshBasicMaterial({color: '#e5262b', transparent: true, opacity: .14}),
    locker: M('#8fa9c9'), locker2: M('#7f9bbf'), bench: M('#b98d5a'),
    canopy: M('#c9d27a', {transparent: true, opacity: .18, depthWrite: false}), cyl: M('#ffffff', {roughness: .45}),
    screen: M('#0d3a7a', {emissive: '#1d5fc0', emissiveIntensity: .7}),
    tank: M('#c9d3e3', {metalness: .3, roughness: .4}), meter: M('#f2c230'),
    camLed: new THREE.MeshBasicMaterial({color: '#e5262b'}), okLamp: new THREE.MeshBasicMaterial({color: '#3ee07a'}),
    amber: new THREE.MeshBasicMaterial({color: '#ffb020'}), spark: new THREE.MeshBasicMaterial({color: '#ffe08a'}),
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
  const C_OLD = new THREE.Color('#8e9c64'), C_BARE = new THREE.Color('#9aa3ad'), C_NEW = new THREE.Color('#a6d93b'), C_AFKIR = new THREE.Color('#d4554c'), C_HIDE = new THREE.Matrix4().makeScale(0, 0, 0);

  // ---------- plan (bpt-overhaul/blender/set_line.py; blender x,y → three x,-z). Every conveyor is a straight run. ----------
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
  const LANE_Y = [7.4, 8.0, 8.6, 9.2];        // PAS output lanes T1..T4 (by plates): short buffers west of the sorter, the troli takes them to the gudang las
  // the line sits dead centre in produksi (x about -7..7), leaving open floor on the west side.
  // Line A climbs straight up from the masuk door through the 2-lane leak tester, PAS sorts, troli to the las room; line 2 runs west
  // into the blast; a troli takes blasted cylinders to the paint booth; the paint chain comes back down beside line A so the
  // finishing run passes through the SAME leak tester (step 12) on its way to the keluar door
  const PATHS = {
    A: new Path([[-.4, -4.2], [-.4, 6.4]], {chain: [1]}),                                      // masuk -> purge -> leak -> hydro -> fisik -> PAS
    afkirH: new Path([[-.4, 3.5], [-2.8, 3.5], [-2.8, 4.2]], {trim0: 1, trim1: 1}),              // reject at uji hidrostatik; the belt stops at the cage edge
    afkirP: new Path([[-.4, 6.4], [-2.8, 6.4], [-2.8, 5.6]], {trim0: 1, trim1: 1}),              // reject at PAS; both lanes end in the one cage, off to the side
    S: new Path([[-.4, 6.4], [-.4, 9.8]], {trim0: 1}),                                         // PAS sorter spine (starts where line A ends)
    OK: new Path([[-.4, 9.8], [-2.8, 9.8]]),                                                   // 0 plates: short buffer, the troli takes them to line 2
    L2: new Path([[-4.25, 5.0], [-10.8, 5.0]], {chain: [1]}),                                 // line 2 runs west (stamping, katup) into the blast at the left, mid-height
    // inspection table north of the paint pallet: the tebal plat inspector lifts blasted cylinders off the pallet onto it; cek bagian dalam at its
    // end, under the chain's start, where the painter hooks them on
    I: new Path([[-7.6, 10.4], [-7.6, 11.75]]),
    // paint chain: hooked on at the booth's west end, east through the booth and back, down beside line A, then the finishing run to keluar
    C: new Path([[-6.8, 12.0], [10.6, 12.0], [10.6, 10.9], [.8, 10.9], [.8, 3.4], [.8, -3.0], [6.4, -3.0], [6.4, -4.95]], {chain: [5]}),   // ends just inside the keluar door
  };
  LANE_Y.forEach((y, i) => { PATHS['T' + (i + 1)] = new Path([[-.4, y], [-2.8, y]], {trim0: 1}); });
  const stop = (pn, x, y, k) => PATHS[pn].stops.push({d: PATHS[pn].dOf(x, y), k});
  ST.forEach((s, k) => s.path && stop(s.path, ...s.xy, k));     // the gudang las and the seal tape have no path: not on a conveyor
  Object.values(PATHS).forEach(p => p.stops.sort((a, b) => a.d - b.d));
  const STPOS = ST.map(s => s.xy && B(...s.xy, 0));
  const STDIR = ST.map((s, k) => { if (!s.path) return V(0, 0, 1); const p = PATHS[s.path]; return p.dir(p.dOf(...s.xy) + (k === K.pas ? -.01 : .01)); });
  const HANG = [0, PATHS.C.dOf(.8, 3.4)];                           // overhead paint chain: booth east and back -> down beside line A -> unload point
  // an operator takes each cylinder off the hook and sets it on the floor conveyor that runs into station 12
  const UNHOOK = B(1.55, 3.2, 0);
  PATHS.C.stops.push({d: HANG[1], k: 'unhook'}); PATHS.C.stops.sort((a, b) => a.d - b.d);
  // blast -> booth by troli (no conveyor): blasted cylinders drop on a pallet at the exit, the troli takes them to the staging pallet in front of the booth
  const PAINT_STAGE = B(-7.0, 9.4, 0), BLAST_STAGE = B(-9.6, 6.85, 0);                    // blast exit pallet sits just north of the blast, a short walk from the booth
  // gudang las (plan): incoming pallet, two weld tables, done pallet; the troli operator walks between the PAS lanes, the gudang and the start of line 2
  const GD = {antre: B(-13.3, 6.6, 0), siap: B(-13.3, 10.6, 0), tables: [B(-15.0, 7.8, .76), B(-15.0, 9.4, .76)]};
  const PORTER = {cap: 12, v: 2.0, tick: .15, turn: 5};           // ONE troli operator does every carry, on one loop; turns at most 5 rad/s
  // loop: PAS lanes -> gudang las -> start of line 2 -> blast exit pallet -> paint staging pallet -> back to the PAS lanes.
  // The cart rides in front of the operator. At each stop he faces PARK, which keeps the cart clear of lanes, pallets, tables and the cage;
  // `rev` segments are walked backwards: the whole corridor out of the gudang, and the last leg into the paint and lane stops,
  // so he arrives already facing PARK.
  const PARK = {lanes: Math.PI, gudang: Math.PI, line: -Math.PI / 2, blast: Math.PI, paint: -Math.PI / 2};
  const WALK = {
    // y 8.12 threads the cart between the blast pallet (y ≤ 7.6), the booth pallet (y ≥ 8.75) and the gudang door (7.35..8.65)
    lanesToGudang: new Path([[-3.8, 8.3], [-6.0, 8.12], [-12.6, 8.12]], {h: 0}),
    gudangToLine: new Path([[-12.6, 8.12], [-4.6, 8.12], [-4.6, 7.35]], {h: 0, rev: [1]}),   // cart nose stops just short of line 2
    lineToBlast: new Path([[-4.6, 7.35], [-6.7, 6.9]], {h: 0}),
    blastToPaint: new Path([[-6.7, 6.9], [-5.5, 7.6], [-5.5, 9.4]], {h: 0, rev: [2]}),
    paintToLanes: new Path([[-5.5, 9.4], [-4.9, 8.2], [-3.8, 8.3]], {h: 0, rev: [2]}),
  };
  const grid = (ctr, i, out) => out.set(ctr.x - .675 + (i % 4) * .45, .12 + Math.floor(i / 12) * .8, ctr.z - .45 + Math.floor(i / 4) % 3 * .45);
  const CAGE = B(-2.8, 4.9, 0);                                     // the one afkir cage, in open floor between line A and line 2
  // 7 slots; the centre column stays free where the two afkir lanes drop cylinders in (x -2.8, y 4.2 and 5.6)
  const CAGE_XY = [[-3.35, 4.35], [-3.35, 4.9], [-3.35, 5.45], [-2.25, 4.35], [-2.25, 4.9], [-2.25, 5.45], [-2.8, 4.9]];
  // masuk (x -0.4) and keluar (x 6.4) on the south wall under the centred line. Trucks back in rear-first (cab out) so they fit side by side;
  // the masuk truck uses the westbound lane (-16.6), the keluar truck the eastbound lane (-14.2), and only one truck manoeuvres on the apron at a time.
  // h -.14 = the yard surface.
  const TRUCK_PATHS = {
    in: [new Path([[70, -16.6], [-3.4, -16.6], [-.4, -13.0], [-.4, -8.0]], {h: -.14, rev: [2, 3]}), new Path([[-.4, -8.0], [-.4, -13.0], [-3.4, -16.6], [-70, -16.6]], {h: -.14})],
    out: [new Path([[-70, -14.2], [9.4, -14.2], [6.4, -11.0], [6.4, -8.0]], {h: -.14, rev: [2, 3]}), new Path([[6.4, -8.0], [6.4, -11.2], [9.4, -14.2], [70, -14.2]], {h: -.14})],
  };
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
  function signTexture(site) {                     // name, then the Pertamina and PERTA logos (drawn once they load)
    const cv = document.createElement('canvas'); cv.width = 2048; cv.height = 256;
    const g = cv.getContext('2d'), t = new THREE.CanvasTexture(cv);
    t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 4;
    const logos = ['pertamina-logo.png', 'perta-logo.png'].map(f => Object.assign(new Image(), {src: ASSET + f}));
    const draw = () => {
      g.fillStyle = '#ffffff'; g.fillRect(0, 0, 2048, 256);
      const gr = g.createLinearGradient(0, 0, 2048, 0); gr.addColorStop(0, '#e5262b'); gr.addColorStop(1, '#0455b5');
      g.fillStyle = gr; g.fillRect(0, 232, 2048, 24);
      let x = 1990;                                  // logos right-aligned: [Pertamina] [PERTA]
      for (const [im, h] of [[logos[1], 128], [logos[0], 92]]) {
        if (!im.complete || !im.naturalWidth) continue;
        const w = im.naturalWidth * h / im.naturalHeight; x -= w; g.drawImage(im, x, 116 - h / 2, w, h); x -= 56;
      }
      g.fillStyle = '#0455b5'; g.textBaseline = 'middle';
      let fs = 120; do g.font = `800 ${fs}px Inter, Arial`; while (g.measureText(site.name.toUpperCase()).width > x - 110 && --fs > 50);
      g.fillText(site.name.toUpperCase(), 64, 120);
      t.needsUpdate = true;
    };
    logos.forEach(im => im.onload = draw); draw(); return t;
  }
  function person(parent, x, z) {
    const g = new THREE.Group();
    const body = new THREE.Mesh(new THREE.CapsuleGeometry(.22, .62, 4, 10), mat.orange); body.position.y = .55;
    const head = new THREE.Mesh(new THREE.SphereGeometry(.16, 12, 10), mat.skin); head.position.y = 1.12;
    const helm = new THREE.Mesh(new THREE.SphereGeometry(.18, 12, 8, 0, Math.PI * 2, 0, Math.PI / 2), mat.white); helm.position.y = 1.16;
    [body, head, helm].forEach(m => { m.castShadow = true; g.add(m); });
    g.position.set(x, 0, z); parent.add(g); return g;
  }
  function makeTruck() {
    const g = new THREE.Group();
    box(7.0, .3, 1.9, mat.dark, .75, .5, 0, g);
    box(5.2, .12, 2.3, mat.frame, -.1, .8, 0, g);
    for (const z of [-1.12, 1.12]) box(5.2, .45, .06, mat.blue2, -.1, .92, z, g);
    box(.06, .45, 2.3, mat.blue2, -2.7, .92, 0, g);
    box(1.7, 1.9, 2.3, mat.white, 3.45, .55, 0, g);
    box(1.72, .22, 2.32, mat.blue, 3.45, 1.15, 0, g);
    box(.06, .7, 2.0, mat.dark, 4.31, 1.6, 0, g);
    const wg = new THREE.CylinderGeometry(.45, .45, .35, 16); wg.rotateX(Math.PI / 2);
    for (const x of [-1.9, -.9, 3.5]) for (const z of [-1.0, 1.0]) { const w = new THREE.Mesh(wg, mat.dark); w.position.set(x, .45, z); w.castShadow = true; g.add(w); }
    const load = new THREE.InstancedMesh(cylGeo, mat.cyl, 24); load.castShadow = true;
    const m4 = new THREE.Matrix4();
    for (let i = 0; i < 24; i++) { load.setMatrixAt(i, m4.makeTranslation(-2.35 + (i % 8) * .62, .92, -.7 + Math.floor(i / 8) * .7)); load.setColorAt(i, C_OLD); }
    g.add(load);
    return {g, load};
  }

  class Truck {
    constructor(site, dir) {
      Object.assign(this, makeTruck());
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
      this.load.count = this.n;
    }
  }

  // ---------- a BPT ----------
  const MAX = 140;
  const dummy = new THREE.Object3D();
  class Site {
    constructor(def) {
      Object.assign(this, def);
      this.group = new THREE.Group(); scene.add(this.group);
      this.pick = []; this.stations = [];
      this.seq = 4200 + Math.floor(R(0, 800));
      this.pExp = R(.004, .009); this.pW = R(.008, .018);
      // today's numbers before the page opened, from ONE set of figures: base cylinders shipped, 27 more between PAS and the truck
      const b = this.base, sh = laneShares(), pass = b + 27;
      this.lanes = {T1: Math.round(pass * sh.T1), T2: Math.round(pass * sh.T2), T3: Math.round(pass * sh.T3), T4: Math.round(pass * sh.T4)};
      this.lanes.OK = pass - this.lanes.T1 - this.lanes.T2 - this.lanes.T3 - this.lanes.T4;
      this.lanes.AFKIR = Math.round(pass * this.pW / (1 - this.pW));
      const pasN = pass + this.lanes.AFKIR;
      this.hydroAfkir = Math.round(pasN * this.pExp / (1 - this.pExp));
      // 'Diproses hari ini' per station (5 is the sum of its lanes); upstream stations run a few ahead, 1–3 also saw the hydro rejects
      this.seedCount = ST.map((_, k) => k === K.las ? pass - this.lanes.OK : k > K.las ? b + (ST.length - 1 - k) * 3 : k === K.pas ? 0 : pasN + (K.pas - k) * 3 + (k <= K.hydro ? this.hydroAfkir : 0));
      this.doneLive = 0; this.afkirLive = 0;
      this.count = ST.map(() => 0); this.hist = ST.map(() => []); this.recentAfkir = [];
      this.cyl = []; this.slots = new Array(MAX).fill(null); this.cage = []; this.cageN = 0;
      this.buildShell(); this.buildLine();
      this.trucks = [new Truck(this, 'in'), new Truck(this, 'out')];
      this.pick.push(...this.trucks.map(t => t.g));
      this.inst = new THREE.InstancedMesh(cylGeo, mat.cyl, MAX); this.inst.castShadow = true;
      this.inst.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
      for (let s = 0; s < MAX; s++) { this.inst.setMatrixAt(s, C_HIDE); this.inst.setColorAt(s, C_OLD); }
      // fixed bounds covering the whole building: the computed sphere would only wrap the first frame's cylinders and break picking
      this.inst.boundingSphere = new THREE.Sphere(V(-2, 1.5, -4), 30);
      this.group.add(this.inst); this.pick.push(this.inst);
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
      const slab = box(29.4, .16, 18, mat.slab, 2.5, -.16, -4, g); box(5, .16, 8.5, mat.slab, -14.7, -.16, -8.75, g); this.pick.push(slab);   // clicking the floor deselects
      this.floor(12.2, 6.6, 17.2, 13, floors.kosong); this.floor(12.2, -.8, 17.2, 6.6, floors.ganti); this.floor(12.2, -5, 17.2, -.8, floors.komp);
      this.floor(-17.2, 4.5, -12.2, 13, floors.las); 
      for (const w of [this.wall(-17.2, 13, 17.2, 13, 5), this.wall(17.2, -5, 17.2, 13, 5)]) {
        for (const [y, h] of [[0, .5], [4.85, .35]]) { const s = w.clone(); s.material = mat.blue; s.scale.set(w.geometry.parameters.width > 1 ? 1 : 1.07, h / 5, w.geometry.parameters.depth > 1 ? 1 : 1.07); s.position.y = y + h / 2; g.add(s); }
      }
      this.wall(-12.2, -5, -1.6, -5, .9); this.wall(.8, -5, 5.2, -5, .9); this.wall(7.6, -5, 17.2, -5, .9);        // south: masuk + keluar under the centred line
      this.wall(-17.2, 4.5, -17.2, 13, .9);                                                                      // west outer wall of the gudang las
      this.wall(-12.2, -5, -12.2, 4.5, .9); this.wall(-12.2, 4.5, -12.2, 7.2, 1.2); this.wall(-12.2, 8.8, -12.2, 13, 1.2);   // produksi west wall (closed) | gudang las door
      this.wall(-17.2, 4.5, -12.2, 4.5, 1.2);
      this.wall(12.2, -5, 12.2, 2.0, 1.2); this.wall(12.2, 3.4, 12.2, 13, 1.2);              // produksi | east annex, ruang ganti door
      this.wall(12.2, -.8, 17.2, -.8, 1.2); this.wall(12.2, 6.6, 17.2, 6.6, 1.2);
      const sign = new THREE.Mesh(new THREE.PlaneGeometry(17, 2.125), new THREE.MeshBasicMaterial({map: signTexture(this)}));
      sign.position.copy(B(-3, 12.83, 4.2)); g.add(sign);
      // ruang ganti (east annex middle): lockers on the east wall, two benches, helmet shelf
      for (let i = 0; i < 11; i++) { const p = P0(16.75, -.2 + i * .58); box(.5, 1.9, .55, i % 2 ? mat.locker : mat.locker2, p.x, 0, p.z, g); }
      for (const y of [.8, 4.6]) { const p = P0(14.6, y); box(.4, .45, 2.4, mat.bench, p.x, 0, p.z, g); }
      { const p = P0(12.65, 5.4); box(.3, .05, 1.6, mat.steel, p.x, 1.3, p.z, g);
        for (let i = 0; i < 3; i++) { const h = new THREE.Mesh(new THREE.SphereGeometry(.15, 10, 6, 0, Math.PI * 2, 0, Math.PI / 2), mat.white); h.position.copy(P0(12.65, 4.85 + i * .45)).setY(1.35); g.add(h); } }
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
        const yaw = Math.atan2(dir.x, dir.z), side = V(dir.z, 0, -dir.x);
        if (chain) put('bed', mid.clone().setY(BELT - .03), yaw, W, .06, L);       // bed top = cylinder base
        else for (let s = .08; s < L; s += .15) put('roller', A.clone().addScaledVector(dir, s).setY(BELT - .03), yaw, W - .04, .028, .028);
        for (const sg of [-1, 1]) {
          put(chain ? 'railY' : 'railG', mid.clone().addScaledVector(side, sg * (W / 2 + .03)).setY(BELT - .01), yaw, .05, .1, L);
          for (let s = .2; s < L; s += 1.4) put(chain ? 'railY' : 'railG', A.clone().addScaledVector(dir, s).addScaledVector(side, sg * W / 2).setY((BELT - .06) / 2), yaw, .05, BELT - .06, .05);
        }
      };
      for (const [name, P] of Object.entries(PATHS)) {
        const ranges = name === 'C' ? [[0, HANG[0]], [HANG[1], P.len]] : [[0, P.len]];
        for (let i = 1; i < P.p.length; i++) for (const [r0, r1] of ranges) {
          const lo = Math.max(P.cum[i - 1], r0), hi = Math.min(P.cum[i], r1); if (hi - lo < .01) continue;
          const e0 = lo === 0 ? (P.trim0 ? -(W / 2 + .04) : W / 2) : lo === P.cum[i - 1] ? W / 2 : 0;
          const e1 = hi === P.len ? (P.trim1 ? -(W / 2 + .04) : W / 2) : hi === P.cum[i] ? W / 2 : 0;
          piece(P.at(lo), P.at(hi), P.chain.includes(i), e0, e1);
        }
      }
      { // overhead hanging chain (booth west end -> through the booth -> down beside line A to the unhook point)
        const P = PATHS.C;
        for (let i = 1; i < P.p.length; i++) {
          const lo = Math.max(P.cum[i - 1], HANG[0]), hi = Math.min(P.cum[i], HANG[1]); if (hi - lo < .01) continue;
          const a = P.at(lo), b = P.at(hi), dir = b.clone().sub(a).normalize(), yaw = Math.atan2(dir.x, dir.z), side = V(dir.z, 0, -dir.x);
          put('ohrail', a.clone().add(b).multiplyScalar(.5).setY(2.98), yaw, .08, .08, hi - lo + .1);
          for (let s = 0; s <= hi - lo; s += 3.2) {
            const p = a.clone().addScaledVector(dir, s);
            if ((s < .5 && i > 1) || hi - lo - s < .5) continue;                // no post at a corner, where the hanging cylinders swing past
            put('ohpost', p.clone().addScaledVector(side, .55).setY(1.55), yaw, .07, 3.1, .07);
            put('ohpost', p.clone().addScaledVector(side, .28).setY(3.07), yaw, .55, .05, .05);
          }
        }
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
      this.porter = {st: 'lanes', t: 0, tick: 0, load: [], walk: null, d: 0, next: null, yaw: PARK.lanes, pos: B(-3.8, 8.3, 0), fig: troli()};
      this.paintStage = []; this.blastStage = []; this.hookT = 0;
      person(g, UNHOOK.x, UNHOOK.z);
      { const p = BLAST_STAGE; box(2.0, .12, 1.5, mat.bench, p.x, 0, p.z, g); }
    }
    buildStation(k) {
      const g = new THREE.Group(), s = ST[k], dir = STDIR[k];
      g.position.copy(STPOS[k]); g.rotation.y = Math.atan2(dir.x, dir.z);
      const local = (x, y) => B(x, y, 0).sub(STPOS[k]).applyAxisAngle(V(0, 1, 0), -g.rotation.y);   // plan point -> this station's frame
      const swap = Math.abs(Math.sin(g.rotation.y)) > .5;
      const P = (x, y, w, hh, d, m, yb = 0) => { const p = local(x, y); return box(swap ? d : w, hh, swap ? w : d, m, p.x, yb, p.z, g); };   // box at plan (x, y): w along plan x, d along plan y
      const man = (x, y) => { const p = local(x, y); return person(g, p.x, p.z); };
      const ring = (r0, r1, color, op) => {
        const m = new THREE.Mesh(new THREE.RingGeometry(r0, r1, 48), new THREE.MeshBasicMaterial({color, transparent: !!op, opacity: op || 1}));
        m.rotation.x = -Math.PI / 2; m.position.y = .014; g.add(m);
      };
      const col = s.auto ? COL.auto : COL.manual, rs = {seal: .8, cat: .7, akhir: .5, stamp: .5, ut: .4, dalam: .4, pasang: .6}[s.key] ?? 1;   // smaller rings where a wall is close
      if (!s.path) { ring((k === K.las ? 2.0 : 1.9) * rs, (k === K.las ? 2.2 : 2.1) * rs, col); } else if (k !== K.leak2) { ring(1.35 * rs, 1.55 * rs, col); const d = new THREE.Mesh(new THREE.CircleGeometry(1.35 * rs, 40), new THREE.MeshBasicMaterial({color: col, transparent: true, opacity: .14})); d.rotation.x = -Math.PI / 2; d.position.y = .01; g.add(d); }
      if (s.cam) ring(1.62 * rs, 1.72 * rs, COL.cam);
      const frame = (len) => {                       // the reel's yellow-green inline test frame over the chain line
        for (const z of [-len / 2, 0, len / 2]) for (const x of [-.42, .42]) box(.09, 2.05, .09, mat.yg, x, 0, z, g);
        for (const x of [-.42, .42]) box(.1, .1, len + .1, mat.yg, x, 1.95, 0, g);
        for (let i = 0; i <= 4; i++) box(.84, .05, .05, mat.yg, 0, 1.98, -len / 2 + i * len / 4, g);
        for (let i = 0; i < 4; i++) { const z = -len / 2 + len * (i + .5) / 4; box(.08, .45, .08, mat.steel, 0, 1.5, z, g); box(.07, .04, .07, M('#b08a3a'), 0, 1.25, z, g); }
        box(.04, .22, len * .7, mat.yg, .45, 1.6, 0, g);
        for (let i = 0; i < 5; i++) box(.03, .09, .09, mat.white, .48, 1.66, -len * .3 + i * len * .15, g);
        box(.02, .32, .9, mat.white, -.45, 1.6, 0, g);
        box(.25, 1.5, .4, mat.white, .62, 0, -(len / 2 + .35), g);                    // control cabinet on the floor
        return 2.35;
      };
      let top = 2.3;
      if (k === K.evak || k === K.vtest) top = frame(k === K.evak ? 2.4 : 2.8);
      else if (k === K.leak) {                              // ONE leak tester with two lanes: line A going north (step 2), finishing run coming back south (step 12)
        const len = 2.4, xs = [.5, -.6, -1.7];
        for (const z of [-len / 2, len / 2]) for (const x of xs) box(.09, 2.05, .09, mat.yg, x, 0, z, g);
        for (const x of xs) box(.1, .1, len + .1, mat.yg, x, 1.95, 0, g);
        for (let i = 0; i <= 3; i++) box(2.3, .05, .05, mat.yg, -.6, 1.98, -len / 2 + i * len / 3, g);
        for (const lx of [0, -1.2]) for (let i = 0; i < 3; i++) { const z = -len / 2 + len * (i + .5) / 3; box(.08, .45, .08, mat.steel, lx, 1.5, z, g); box(.07, .04, .07, M('#b08a3a'), lx, 1.25, z, g); }
        box(.04, .22, len * .7, mat.yg, .55, 1.6, 0, g);
        for (let i = 0; i < 5; i++) box(.03, .09, .09, mat.white, .58, 1.66, -len * .3 + i * len * .15, g);
        box(.02, .32, .9, mat.white, -1.75, 1.6, 0, g);
        top = 2.35;
      } else if (k === K.leak2) top = 2.35;                 // same machine as station 2 (its second lane)
      else if (k === K.hydro) {                        // blue hydrostatic retester + listen-only audit kit
        for (const z of [-1.2, 1.2]) for (const x of [-.45, .45]) box(.1, 2.45, .1, mat.hydro, x, 0, z, g);
        for (const x of [-.45, .45]) for (const y of [1.5, 2.38]) box(.1, .1, 2.5, mat.hydro, x, y, 0, g);
        for (let i = 0; i < 6; i++) { const z = -1.2 + (i + .5) * 2.4 / 6; box(.035, .11, .11, mat.white, .5, 1.66, z, g); box(.06, .06, .06, mat.amber, .5, 1.25, z, g); box(.05, .5, .05, mat.glass, .2, 1.85, z + .12, g); }
        box(.55, .5, .45, mat.blue2, 1.05, 0, -1.0, g);
        box(.08, 2.4, .08, mat.dark, .9, 0, -1.45, g); box(.36, .2, .2, mat.dark, .78, 2.35, -1.45, g);
        const led = new THREE.Mesh(new THREE.SphereGeometry(.05, 8, 6), mat.camLed); led.position.set(.58, 2.48, -1.45); g.add(led);
        top = 2.75;
      } else if (k === K.press) { box(.7, 1.7, .8, mat.dkgreen, .8, 0, 0, g); box(.5, .35, .55, mat.dkgreen, .42, 1.3, 0, g); box(.1, .45, .1, mat.steel, .12, .95, 0, g); top = 2.1; }
      else if (k === K.pas) {                          // PERTA PAS weighing + camera machine
        box(.3, 1.75, 1.4, mat.white, -.66, 0, 0, g);                                       // east panel
        for (const z of [-.525, .525]) box(.3, 1.75, .35, mat.white, .66, 0, z, g);          // west panel, open low in the middle: the afkir outlet
        box(.3, .35, .7, mat.white, .66, 1.4, 0, g);
        box(1.62, .32, 1.44, mat.blue, 0, 1.75, 0, g); box(1.0, .05, .9, mat.blue2, 0, BELT - .1, 0, g);
        box(.3, .18, .18, mat.dark, 0, 2.07, .45, g);
        const led = new THREE.Mesh(new THREE.SphereGeometry(.05, 8, 6), mat.camLed); led.position.set(.16, 2.2, .45); g.add(led);
        box(.06, 1.35, .06, mat.dark, -.95, 0, 0, g); box(.06, .45, .6, mat.screen, -.92, 1.35, 0, g);
        top = 2.5;
      } else if (k === K.las) {                        // gudang · ruang las: pallet in, two weld tables, pallet out; cylinders come and go by troli
        for (const t of GD.tables) {
          const p = local(-15.9, -t.z), q = t.clone().sub(STPOS[k]);
          box(1.0, .76, .7, mat.steel, q.x, 0, q.z, g); person(g, p.x, p.z);
          const u = local(-16.55, -t.z + .5); box(.4, .45, .5, mat.blue2, u.x, 0, u.z, g);
          const bt = new THREE.Mesh(new THREE.CylinderGeometry(.11, .11, 1.3, 10), M('#1f4f99')); const bp = local(-16.75, -t.z - .4); bt.position.set(bp.x, .65, bp.z); g.add(bt);
        }
        for (const ctr of [GD.antre, GD.siap]) { const q = ctr.clone().sub(STPOS[k]); box(2.0, .12, 1.5, mat.bench, q.x, 0, q.z, g); }
        for (let i = 0; i < 6; i++) { const p = local(-16.4 + (i % 3) * .14, 10.6 + Math.floor(i / 3) * .14); box(.11, .01, .11, mat.steel, p.x, 0, p.z, g); }
        top = 2.2;
      } else if (k === K.stamp) {                      // stamping table south of line 2 (anvil, punches), its operator between it and the line
        P(-4.55, 3.75, .8, .78, .5, mat.bench); P(-4.55, 3.75, .22, .14, .14, mat.dark, .78);
        for (let i = 0; i < 4; i++) P(-4.8 + i * .06, 3.62, .02, .1, .02, mat.steel, .78);
        man(-4.55, 4.4); top = 1.8;
      } else if (k === K.ut) { man(-8.3, 10.75); P(-8.03, 10.75, .12, .1, .18, mat.meter, .95); top = 1.8; }   // inspector west of the table, ultrasonic gauge in hand
      else if (k === K.dalam) {                        // inspection camera on a gooseneck over the table end (its lamp post), monitor on the post
        man(-8.3, 11.7); P(-7.18, 11.75, .03, .22, .32, mat.screen, .95);              // monitor on the gooseneck post, facing the inspector
        P(-7.38, 11.75, .45, .04, .04, mat.dark, 1.3); P(-7.6, 11.75, .06, .1, .06, mat.dark, 1.2); top = 1.8;
      } else if (k === K.pasang) {                     // valve fitting machine like Lepas Katup's, column east of the run; torque readout 11 Nm
        box(.16, 2.0, .16, mat.dkgreen, .55, 0, 0, g); box(.62, .18, .18, mat.dkgreen, .27, 1.85, 0, g); box(.3, .35, .3, mat.blue2, 0, 1.42, 0, g); box(.05, .45, .05, mat.steel, 0, .98, 0, g);
        const cv = document.createElement('canvas'); cv.width = 128; cv.height = 64;
        const x = cv.getContext('2d'); x.fillStyle = '#0d3a7a'; x.fillRect(0, 0, 128, 64); x.fillStyle = '#7ef09b'; x.font = '700 30px Inter, Arial'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillText('11 Nm', 64, 34);
        const tx = new THREE.CanvasTexture(cv); tx.colorSpace = THREE.SRGBColorSpace;
        const scr = new THREE.Mesh(new THREE.PlaneGeometry(.32, .16), new THREE.MeshBasicMaterial({map: tx})); scr.position.set(.64, 1.55, 0); scr.rotation.y = Math.PI / 2; g.add(scr);
        box(.04, .22, .36, mat.dark, .61, 1.44, 0, g);
        top = 2.4;
      } else if (k === K.valve) { box(.16, 2.0, .16, mat.dkgreen, -.55, 0, 0, g); box(.62, .18, .18, mat.dkgreen, -.27, 1.85, 0, g); box(.3, .35, .3, mat.blue2, 0, 1.42, 0, g); box(.05, .45, .05, mat.steel, 0, .98, 0, g); top = 2.4; }
      else if (k === K.seal) {                         // seal tape: 2 small bench machines (PERTA touchscreen, PTFE spools), 2 operators
        for (const x of [-11.0, -9.4]) {
          const b = local(x, 11.9), o = local(x, 11.05);
          box(1.2, .78, .7, mat.steel, b.x, 0, b.z, g);                                  // bench
          box(.6, .5, .5, M('#2b2f38'), b.x - .1, .78, b.z, g);                          // machine cabinet
          box(.3, .22, .03, mat.screen, b.x - .1, 1.05, b.z + .27, g);                    // touchscreen on the operator's side
          for (let i = 0; i < 3; i++) { const sp = new THREE.Mesh(new THREE.CylinderGeometry(.07, .07, .05, 12), M('#1f6fe0')); sp.position.set(b.x + .42 - i * .12, .81, b.z + .22); g.add(sp); }
          for (let i = 0; i < 4; i++) { const v = new THREE.Mesh(new THREE.CylinderGeometry(.025, .03, .08, 8), M('#c9a24a', {metalness: .6})); v.position.set(b.x - .45 + i * .07, .82, b.z + .2); g.add(v); }
          person(g, o.x, o.z);
        }
        top = 2.0;
      } else if (k === K.blast) {                      // bigger green shot-blast cabinet on the left; line 2 runs in, blasted cylinders drop on the exit pallet
        box(2.2, 2.7, 2.6, mat.dkgreen, 0, 0, 0, g); box(1.3, .8, 1.6, mat.dkgreen, 0, 2.7, 0, g);
        const dc = new THREE.Mesh(new THREE.CylinderGeometry(.5, .5, 3.0, 14), M('#7f8784', {metalness: .4})); dc.position.set(1.9, 1.5, .5); dc.castShadow = true; g.add(dc);
        box(1.0, .3, .3, mat.steel, 1.2, 3.0, .5, g);
        box(.5, 1.2, .3, mat.white, 1.25, 0, -.55, g); box(.04, .3, .24, mat.screen, 1.0, .85, -.55, g);   // control panel on the south side
        person(g, 1.7, -.6);                           // machine operator
        top = 3.9;
      } else if (k === K.cat) {                        // paint booth on the north side; the chain runs east through it
        const swap = Math.abs(Math.sin(g.rotation.y)) > .5;
        const pbox = (x0, y0, x1, y1, h, m, yb = 0) => { const c = local((x0 + x1) / 2, (y0 + y1) / 2), dx = Math.abs(x1 - x0), dy = Math.abs(y1 - y0); return box(swap ? dy : dx, h, swap ? dx : dy, m, c.x, yb, c.z, g); };
        // 3/4 width, flush right against the east wall (x -6.1..12.05); the west end wall leaves a gap where the chain comes in
        pbox(-6.1, 12.5, 12.05, 12.7, 2.8, mat.booth); pbox(-5.6, 12.4, 11.55, 12.5, 2.0, mat.filter, .4);
        pbox(11.95, 10.2, 12.05, 12.7, 3.0, mat.booth);
        pbox(-6.15, 10.2, -6.05, 11.4, 3.0, mat.booth); pbox(-6.15, 12.6, -6.05, 12.7, 3.0, mat.booth); pbox(-6.15, 11.4, -6.05, 12.6, .3, mat.booth, 3.0);
        pbox(-6.1, 10.15, 12.05, 10.25, .9, mat.booth); pbox(-6.1, 10.15, 12.05, 10.25, .12, mat.booth, 3.3);
        const roof = pbox(-6.1, 10.2, 12.05, 12.7, .05, mat.canopy, 3.35); roof.castShadow = false;
        for (const x of [2.6]) { const p = local(x, 11.45); person(g, p.x, p.z); const gun = local(x + .3, 11.45); box(.08, .08, .3, mat.dark, gun.x, 1.0, gun.z, g); }   // 1 sprayer between the rails
        { const p = local(-6.6, 10.9); person(g, p.x, p.z); }                                   // hooks cylinders onto the chain
        pbox(-8.0, 8.75, -6.0, 10.05, .12, mat.bench);                                           // staging pallet from the blast troli
        for (let x = -4.4; x <= 10; x += 3.6) {
          pbox(x - .12, 12.32, x + .12, 12.42, .25, mat.dark, 1.6);
          const d = new THREE.Mesh(new THREE.CylinderGeometry(.18, .18, .9, 12), mat.steel); const p = local(x, 12.0); d.position.set(p.x, 3.8, p.z); g.add(d);
        }
        top = 3.9;
      } else if (k === K.tebalcat) { box(.35, .9, .35, mat.white, .9, 0, .55, g); box(.12, .18, .06, mat.meter, .9, .9, .55, g); person(g, .95, -.35); top = 1.9; }
      else if (k === K.akhir) {
        box(.62, .04, .62, mat.steel, 0, BELT - .04, 0, g);
        box(.06, 1.15, .06, mat.dark, -.55, 0, 0, g); box(.08, .22, .34, mat.dark, -.55, 1.15, 0, g);
        const l = new THREE.Mesh(new THREE.SphereGeometry(.07, 10, 8), mat.okLamp); l.position.set(-.55, 1.48, 0); g.add(l);
        top = 1.9;
      }
      const lamp = new THREE.Mesh(new THREE.SphereGeometry(.12, 12, 8), new THREE.MeshBasicMaterial({color: col}));
      const lp = {stamp: [-4.08, 3.55, 1.3], ut: [-7.2, 10.75, 1.3], dalam: [-7.15, 11.75, 1.3]}[s.key];   // on a post beside a manual table
      if (lp) { P(lp[0], lp[1], .05, lp[2], .05, mat.dark); lamp.position.copy(local(lp[0], lp[1])).setY(lp[2] + .1); }
      else lamp.position.y = top - .35;                                              // on its machine or frame
      if (s.path && k !== K.leak2) g.add(lamp);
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
        w0: q10(forcePass ? R(W_LO, W_HI) : rng() < this.pW ? R(4640, 4749) : R(W_LO, W_HI)),
        painted: false,
        year: 2008 + Math.floor(R(0, 14)), thick: Math.round(R(60, 80)), tp: Math.round(R(1950, 2280)), spbe: this.trucks?.[0].spbe ?? `SPBE ${this.code}`,
        s: 'move', route: [{p: 'A', from: 0, to: PATHS.A.len}], leg: 0, d: 0, si: 0, next: 1, wait: 0, log: [], pos: V(0, 0, 0), slot, spin: R(0, 6.28),
      };
      this.slots[slot] = c; this.cyl.push(c); return c;
    }
    free(c) { this.slots[c.slot] = null; this.inst.setMatrixAt(c.slot, C_HIDE); this.cyl.splice(this.cyl.indexOf(c), 1); }
    log(c, k, t = clock(), bump = true) {
      const h = hasil(c, k); c.log[k] = {t, h};
      this.hist[k].unshift({id: c.id, t, h}); this.hist[k].length = Math.min(this.hist[k].length, 5); if (bump) this.count[k]++;
    }
    passes(c, k) { return k === K.las ? plates(c.w0) > 0 : k === K.tebalcat ? sampled(c) : true; }   // stations that leave a log line for this cylinder
    place(c, pn, d, rest = []) { c.route = [{p: pn, from: d, to: PATHS[pn].len, end: {C: 'truck', L2: 'blastStage', I: 'hook'}[pn]}, ...rest]; c.leg = 0; c.d = d; c.si = firstStop(pn, d); }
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
        if (i % 2) { c.exp = R(10.2, 12.5); back(c, 4); } else { c.w0 = q10(R(4640, 4749)); back(c, 6); }
        this.toCage(c);
      }
      for (const pn of ['C', 'L2', 'A']) {
        const P = PATHS[pn], ds = [];
        for (let d = .6; d < P.len - .6; d += GAP * R(1.7, 3.2)) ds.push(d);
        for (const d of ds.reverse()) {
          const st = P.stops.slice(firstStop(pn, d)).find(x => typeof x.k === 'number'), next = st ? st.k : pn === 'L2' ? K.blast + 1 : ST.length;
          const c = this.newCyl(pn !== 'A' || next > K.leak); this.place(c, pn, d);
          c.next = next; back(c, next); c.painted = next > K.cat;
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
      if (st.k === 'unhook') { c.wait = .7; return; }                     // lifted off the hook onto the floor conveyor
      const k = st.k, A = PATHS.A, n = plates(c.w0);
      if (k === K.blast && !c.log[K.seal]) { this.log(c, K.seal); this.sealT = 1.2; }    // its valve went through the seal-tape benches
      if (k === K.tebalcat && !sampled(c) && !ST[k].down) { c.next = k + 1; this.count[k]++; return; }   // tebal cat is sampled 1 in 20; the rest pass straight through
      c.next = k + 1; c.wait = ST[k].dwell; this.log(c, k);
      if (k === K.hydro && c.exp > 10) { this.hydroAfkir++; this.afkirLive++; c.after = () => { this.place(c, 'afkirH', 0); c.route[0].end = 'cage'; }; }   // straight off at the hydro station
      else if (k === K.pas) {                                             // PAS sorts by plates: T1..T4 -> buffer lane (troli to gudang las), OK -> katup, AFKIR -> cage
        const S = PATHS.S, lane = laneOf(c.w0); this.lanes[lane]++;
        if (lane === 'AFKIR') this.afkirLive++;
        c.route = [{p: 'A', from: c.d, to: A.len},
          ...(lane === 'AFKIR' ? [{p: 'afkirP', from: 0, to: PATHS.afkirP.len, end: 'cage'}]
            : lane === 'OK' ? [{p: 'S', from: 0, to: S.len}, {p: 'OK', from: 0, to: PATHS.OK.len, end: 'pickup'}]
            : [{p: 'S', from: 0, to: S.dOf(-2.0, LANE_Y[n - 1])}, {p: lane, from: 0, to: PATHS[lane].len, end: 'pickup'}])];
        c.leg = 0;
        if (lane === 'OK') c.after = () => { c.next = K.stamp; };           // no plates needed: it skips the gudang las
      } else if (k === K.cat) c.painted = true;
    }
    legEnd(c) {
      const leg = c.route[c.leg], nx = c.route[c.leg + 1];
      if (leg.end === 'pickup' || leg.end === 'hook') return;             // waits at the lane end for the troli / at the table end for the painter
      if (leg.end === 'blastStage') { c.s = 'bstage'; this.blastStage.push(c); return; }
      // the sorter spine only takes the next cylinder when its first 1.8 m are empty, so nothing ever waits inside the PAS on top of another
      if (nx) { if (this.clear(nx.p, nx.p === 'S' ? GAP : nx.from, c)) { c.leg++; c.d = nx.from; c.si = firstStop(nx.p, nx.from); } return; }
      if (leg.end === 'truck') {
        const t = this.trucks[1];
        if (t.st === 'dock' && t.n < 24 && !this.loading) {           // lifted onto its bed slot; counted when it lands (see step)
          c.s = 'load'; this.loading = c; const m = new THREE.Matrix4(); t.load.getMatrixAt(t.n, m);
          c.pos.setFromMatrixPosition(m).applyMatrix4(t.g.matrixWorld);
        }
      } else if (leg.end) this.toCage(c);
    }
    step(dt) {
      this.trucks.forEach(t => t.update(dt));
      const tin = this.trucks[0];
      this.intakeT = (this.intakeT || 0) - dt;
      if (tin.st === 'dock' && tin.n > 0 && this.intakeT <= 0 && this.clear('A', 0) && this.clear('A', GAP * .5)) {
        const c = this.newCyl(false);
        if (c) {
          tin.n--; this.intakeT = 1.7 / this.speed; c.spbe = tin.spbe; c.si = firstStop('A', 0);
          const m = new THREE.Matrix4(); tin.load.getMatrixAt(tin.n, m); c.rp = V(0, 0, 0).setFromMatrixPosition(m).applyMatrix4(tin.g.matrixWorld); c.rf = c.pf = 0;
          // demo cadence: one sure reject every 20 intakes (about 75 s), alternating PAS and hydro, so a pitch always sees the afkir lanes work
          if (this.seq >= this.rejectAt) { if (this.rejectHydro) c.exp = R(10.2, 13); else c.w0 = q10(R(4640, 4749)); this.rejectHydro = !this.rejectHydro; this.rejectAt = this.seq + 20; }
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
      this.porterStep(dt); this.gudangStep(dt);
      // the tebal plat inspector takes the next staged cylinder onto the inspection table; a painter hooks checked ones onto the chain whenever there is a gap
      if (this.paintStage.length && this.clear('I', 0)) { const c = this.paintStage.shift(); c.s = 'move'; this.place(c, 'I', 0); }
      this.hookT -= dt * this.speed;
      const ready = this.cyl.find(c => c.s === 'move' && c.route[c.leg].p === 'I' && c.d >= PATHS.I.len - 1e-6 && !(c.wait > 0));
      if (ready && this.hookT <= 0 && this.clear('C', 0)) { this.place(ready, 'C', 0); this.hookT = .3; }
      this.paintStage.forEach((c, i) => grid(PAINT_STAGE, i, c.pos));
      this.blastStage.forEach((c, i) => grid(BLAST_STAGE, i, c.pos));
      for (const c of this.cyl) {
        let hang = false;
        if (c.s === 'move') {
          const pn = c.route[c.leg].p; PATHS[pn].at(c.d, c.pos);
          hang = pn === 'C' && c.d >= HANG[0] && c.d < HANG[1]; c.pos.y = hang ? HANG_Y : BELT;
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
        this.inst.setColorAt(c.slot, c.s === 'cage' || (c.s === 'move' && c.route[c.leg].p.startsWith('afkir')) ? C_AFKIR : c.painted ? C_NEW : c.next > K.blast ? C_BARE : C_OLD);
      }
      this.inst.instanceMatrix.needsUpdate = true; this.inst.instanceColor.needsUpdate = true;
      if (this.loading && !this.loading.tw) {                             // landed on the keluar truck
        const c = this.loading; this.loading = null; this.trucks[1].n++; this.doneLive++; c.s = 'gone'; this.free(c);
      }
      this.sealT = (this.sealT || 0) - dt;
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
      if (p.st === 'lanes') {                    // pick the front cylinder of T1..T4 / OK
        const ready = [...LANE_Y.map((_, i) => 'T' + (i + 1)), 'OK'].map(pn => this.cyl.find(c => c.s === 'move' && c.route[c.leg].p === pn && c.d >= PATHS[pn].len - 1e-3)).find(Boolean);
        if (ready && !full) { ready.s = 'carry'; p.load.push(ready); return; }
        if (full || (p.load.length && p.t > 2.5) || (!p.load.length && (this.gd.siap.length || this.blastStage.length) && p.t > 1)) go('lanesToGudang', 'gudang');
      } else if (p.st === 'gudang') {            // drop the ones that need plates, take the welded ones
        const raw = p.load.find(c => !c.welded && plates(c.w0) > 0);
        if (raw) { p.load.splice(p.load.indexOf(raw), 1); raw.s = 'gudang'; raw.g = 'antre'; this.gd.antre.push(raw); return; }
        if (this.gd.siap.length && !full) { const c = this.gd.siap.shift(); c.s = 'carry'; p.load.push(c); return; }
        go('gudangToLine', 'line');
      } else if (p.st === 'line') {              // welded + OK cylinders onto line 2
        if (p.load.length) { if (this.clear('L2', 0)) { const c = p.load.shift(); c.s = 'move'; this.place(c, 'L2', 0); } return; }
        go('lineToBlast', 'blast');
      } else if (p.st === 'blast') {             // take blasted cylinders from the exit pallet
        if (this.blastStage.length && !full) { const c = this.blastStage.shift(); c.s = 'carry'; p.load.push(c); return; }
        go('blastToPaint', 'paint');
      } else if (p.st === 'paint') {             // leave them on the staging pallet for the painter who hooks them on
        if (p.load.length) { const c = p.load.shift(); c.s = 'stage'; this.paintStage.push(c); return; }
        go('paintToLanes', 'lanes');
      }
    }
    gudangStep(dt) {
      const gd = this.gd;
      if (ST[K.las].down) return;                                             // las stopped (AutoERP status)
      gd.tables.forEach((c, i) => {
        if (!c && gd.antre.length) { c = gd.tables[i] = gd.antre.shift(); c.g = 'las'; c.weldT = Math.max(1.5, plates(c.w0) * 1.4); c.pos.copy(GD.tables[i]); }
        if (c && (c.weldT -= dt * this.speed) <= 0) { this.log(c, K.las); c.next = K.stamp; c.welded = true; c.g = 'siap'; gd.siap.push(c); gd.tables[i] = null; }
      });
      gd.antre.forEach((c, i) => grid(GD.antre, i, c.pos));
      gd.siap.forEach((c, i) => grid(GD.siap, i, c.pos));
    }
    get done() { return this.base + this.doneLive; }
    get afkir() { return this.hydroAfkir + this.lanes.AFKIR; }        // hydro rejects + the PAS afkir lane
    get passRate() { return 100 * this.done / (this.done + this.afkir); }
    processed(k) { return k === K.pas ? Object.values(this.lanes).reduce((a, b) => a + b) : this.seedCount[k] + this.count[k]; }
    stationState(k) {
      if (k === K.seal) return {busy: this.sealT > 0, cur: null, queue: 0};
      if (k === K.las) {
        const t = this.gd.tables.filter(Boolean);
        return {busy: !!t.length, cur: t[0], queue: this.gd.antre.length + this.porter.load.filter(c => !c.welded && plates(c.w0) > 0).length + this.cyl.filter(c => c.s === 'move' && c.route[c.leg].p[0] === 'T').length};
      }
      const mv = this.cyl.filter(c => c.s === 'move'), line = ST[k].path;
      let cur = mv.find(c => c.wait > 0 && PATHS[c.route[c.leg].p].stops[c.si - 1]?.k === k), held = false;   // the stop it is actually standing at
      if (!cur && k === K.pas) { cur = mv.find(c => c.route[c.leg].p === 'A' && c.d >= PATHS.A.len - 1e-6); held = !!cur; }   // weighed, waiting for the sorter
      // queue: blocked cylinders on this station's own line (the blast also queues the ones whose seal-tape step is next)
      return {busy: !!cur, held, cur, queue: mv.filter(c => (c.next === k || (k === K.blast && c.next === K.seal)) && !(c.wait > 0) && c.blocked && c.route[c.leg].p === line).length + (k === K.ut ? this.paintStage.length : 0)};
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
      // pin 11 sits over the east half of the booth, off the building sign
      st.pin = pin(`<span class="n" style="background:${c}">${k}</span><span class="t">${esc(st.n)}${st.down ? ' · ' + st.down.txt : ''}</span>`, '', at((k === K.cat ? PIN11.clone() : st.pinXY ? B(...st.pinXY, 0) : STPOS[k].clone()).setY(s.stations[k].top)), () => select({type: 'station', k}));
      st.pin.st = true;
    });
    const label = (icon, bg, text, p, msg, cls = '') => pin(`<span class="n" style="background:${bg}">${icon}</span><span class="t">${text}</span>`, cls, at(p), () => toast(msg));
    label('✕', '#ffd0d0', 'Afkir', CAGE.clone().setY(1.9), 'Satu kandang afkir: jalur dari uji hidrostatik (pengembangan > 10%) dan jalur dari PAS (butuh > 4 plat) berakhir di sini');
    label('⇶', '#dbe7fb', 'Sortir PAS · T1–T4 · OK', B(-1.6, 8.6, 1.3), 'PAS memilah per jumlah plat: T1–T4 dibawa troli ke gudang las; OK dibawa troli langsung ke stamping; AFKIR ke kandang');
    label('▦', '#f6c3b3', 'Gudang · Las', B(-14.7, 11.5, 1.6), 'Gudang (ruang las): tabung T1–T4 datang dengan troli, ditambah plat + dilas, lalu dibawa troli kembali ke lini');
    label('⤓', COL.manual, 'Turun gantungan', UNHOOK.clone().setY(1.9), `Operator menurunkan tabung dari konveyor gantung (cat) ke konveyor lantai menuju stasiun ${K.pasang} (pasang katup)`);
    label('⚙', '#f6e7a6', 'Kompresor', B(15.0, -2.6, 1.9), 'Ruang kompresor: udara tekan untuk mesin uji dan konveyor');
    label('⌂', '#e3e9f2', 'Ruang Ganti', B(14.7, 3.0, 2.3), 'Ruang ganti operator: loker, bangku, rak helm');
    label('↓', '#dbe7fb', 'Masuk · dari SPBE', B(-.4, -5, 1.7), 'Pintu masuk: operator seal tape membongkar truk SPBE langsung ke lini A');
    label('↑', '#dbe7fb', 'Keluar · ke SPBE', B(6.4, -5, 1.7), 'Pintu keluar: tabung lolos timbang akhir dimuat ke truk');
    s.trucks.forEach(t => { const tv = V(0, 0, 0); t.pin = pin(`<span class="n" style="background:#dbe7fb">⛟</span><span class="t">${t.out ? 'Truk keluar' : 'Truk masuk'} · ${t.plate}</span>`, '', () => tv.copy(t.g.position).setY(3.3), () => select({type: 'truck', t})); t.pin.truck = t; });
  }
  const tmpV = V(0, 0, 0), placed = [], PIN11 = B(9, 11.45, 0);   // pin 11 sits over the east half of the booth, off the sign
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
    if (s?.type === 'station') flyTo(s.k === K.cat ? PIN11 : STPOS[s.k], s.k === K.las ? V(-8, 12, 13) : V(-9, 10, 12), 1.1);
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
    else if (o) select({type: 'station', k: o.userData.st === K.leak && hit.point.x > STPOS[K.leak].x + .6 ? K.leak2 : o.userData.st});   // the leak tester's east lane is the second leak test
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
      ['Afkir', num(D.afkir), `${num(D.afkir_pengembangan)} hidro · ${num(D.afkir_berat)} berat`],
      ['Operator', num(D.operators), 'Shift A · tanpa identitas']];
    return [['Tabung hari ini', num(s.done + s.afkir), `<em>▲ ${num(s.doneLive + s.afkirLive)}</em> sejak dibuka`], ['Lolos', pct(s.passRate) + '%', 'rentang 4,95–5,05 kg'],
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
    <div class="chips"><span class="chip ${st.auto ? 'auto' : 'man'}">${st.auto ? 'Auto' : 'Manual'}</span>${st.down ? `<span class="chip bad">${st.down.txt}</span>` : `<span class="chip ${ss.held ? 'warn' : ss.busy ? 'ok' : ''}">${ss.held ? 'Tertahan' : ss.busy ? 'Memproses' : 'Siap'}</span>`}${st.cam ? `<span class="chip rec">${st.cam} merekam</span>` : ''}${st.auto ? '' : '<span class="chip">Operator · Shift A</span>'}</div>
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
  const atSt = c => heldAtPas(c) ? K.pas : Math.min(ST.length - 1, Math.max(1, c.wait > 0 ? c.next - 1 : c.next));
  function where(c) {
    const p = pathOf(c);
    if (p === 'cage') return 'Kandang afkir';
    if (c.s === 'scrap') return 'Diangkut dari kandang afkir';
    if (atUnhook(c)) return 'Turun gantungan';
    if (heldAtPas(c)) return 'Cek Berat · tunggu sortir';
    if (c.s === 'load') return 'Dimuat ke truk';
    if (c.s === 'carry') return c.next > K.blast ? 'Troli → booth cat' : c.welded || plates(c.w0) <= 0 ? `Troli → lini (stasiun ${K.stamp})` : 'Troli → gudang las';
    if (c.s === 'stage') return 'Booth cat · antre tebal plat';
    if (c.s === 'move' && c.route[c.leg].p === 'I' && c.d >= PATHS.I.len - 1e-6 && !(c.wait > 0)) return 'Booth cat · tunggu digantung';
    if (c.s === 'bstage') return 'Sandblast selesai · tunggu troli';
    if (c.s === 'move' && c.route[c.leg].p === 'L2' && c.next > K.blast) return 'Keluar sandblast · tunggu troli';
    if (c.s === 'move' && c.route[c.leg].p === 'OK') return 'Jalur OK · tunggu troli';
    if (c.s === 'gudang') return {antre: 'Gudang las · antre', las: 'Gudang las · dilas', siap: 'Gudang las · tunggu troli'}[c.g];
    if (p.startsWith('afkir')) return 'Ke kandang afkir';
    if (p === 'S') return 'Sortir PAS';
    if (p[0] === 'T') return `Jalur PAS ${p} · tunggu troli`;
    return esc(ST[atSt(c)].n);
  }
  function cylStatus(c) {
    if (c.s === 'cage' || c.s === 'scrap') return `<span class="chip bad">Afkir · ${c.reason}</span>`;
    if (c.s === 'gone' || c.s === 'load') return `<span class="chip ok">Selesai · dimuat ke truk</span>`;
    const p = pathOf(c);
    if (p.startsWith('afkir')) return `<span class="chip warn">${where(c)}</span>`;
    return `<span class="chip ok">${(p === 'A' || p === 'C') && !heldAtPas(c) && !atUnhook(c) ? 'Di lini · stasiun ' + atSt(c) : where(c)}</span>`;
  }
  function cylPanel(c) {
    const p = plates(c.w0), done13 = !!c.log[K.akhir];
    return `<div class="ph"><div class="ic" style="background:#eef8dc;color:#4d7a0f">3kg</div><div><div class="ey">Tabung LPG 3 kg · ${c.doc}</div><h3>${c.id}</h3><div class="mut">Thn. buat ${c.year} · ${c.spbe}</div></div><button class="x" data-close>×</button></div>
    <div class="chips">${data ? '<span class="chip warn">Simulasi</span>' : ''}${cylStatus(c)}${c.log[K.pas] && p <= 4 ? `<span class="chip">Jalur ${p > 0 ? 'T' + p : 'OK'}</span>` : ''}</div>
    <div class="grid">
      <div class="st"><small>Berat awal</small><b>${c.log[K.pas] ? kg(c.w0) + ' kg' : '—'}</b></div>
      <div class="st"><small>Plat ditambah</small><b>${c.log[K.pas] ? (p > 4 ? '> 4' : Math.max(0, p)) : '—'}</b></div>
      <div class="st"><small>Berat akhir</small><b>${done13 ? kg(finalW(c)) + ' kg' : '—'}</b></div>
      <div class="st"><small>Pengembangan</small><b>${c.log[K.hydro] ? pct(c.exp) + '%' : '—'}</b></div>
    </div>
    <div class="row"><span>Posisi</span><span>${c.s === 'gone' ? 'Truk ke SPBE' : where(c)}</span></div>
    <div class="row"><span>Masa uji s.d.</span><span>${c.s === 'cage' || c.s === 'scrap' ? '— (afkir)' : c.log[K.stamp] ? DUE : 'setelah stamping'}</span></div>
    <div class="row"><span>Bukti kamera</span><span>${c.log[K.hydro] ? `IMG-${bpt.code}-${String(K.hydro).padStart(2, '0')}-${c.log[K.hydro].t.replace(/:/g, '')}.jpg` : '—'}</span></div>
    ${c.log[K.pas] ? `<div class="row"><span>Bukti timbang</span><span>IMG-${bpt.code}-${String(K.pas).padStart(2, '0')}-${c.log[K.pas].t.replace(/:/g, '')}.jpg</span></div>` : ''}`;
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
    // {aksi: 'stasiun', stasiun: 1..18} | {aksi: 'zoom_masuk' | 'zoom_keluar', kali: 1..5} | {aksi: 'awal' | 'denah'}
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
