// BPT Live: the 3D twin of a BPT (Bengkel Pemeliharaan Tabung) for the bpt app.
// Generated from tools/bpt_live_ujb.html (BPT Ujung Berung's own static twin) by tools/port_twin_ujb.py, one mountable module:
// mount(host, {assetBase, snapshot, seed, onBack, onOpen, onSearch, onPeta}) -> {update, perintah, pause, resume, dispose}.
// It renders into a shadow root (no global CSS, no global listeners) and is sized by its host element.
// With an AutoERP snapshot the plant, stations, operators, station status and daily totals are real;
// this twin is static: no simulated cylinders move in it yet.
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
  <label class="search">⌕ <input id="q" placeholder="Cari nomor atau nama stasiun…"></label>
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
  <div class="tabs"><button data-tab="st" class="on" id="tabSt">Stasiun</button><small id="tblSite"></small></div>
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
  const finalW = c => c.w0 + plates(c.w0) * PLATE;
  const lolos = g => g >= 4950 && g <= 5050;
  const laneOf = g => { const n = plates(g); return n > 4 ? 'AFKIR' : n <= 0 ? 'OK' : 'PLAT'; };   // PAS exits; the plate count stays in the log
  console.assert(plates(4930) === 1 && plates(4960) === 0 && plates(4950) === 0 && plates(4940) === 1 && plates(4760) === 4 && plates(4750) === 5, 'plates');
  console.assert(lolos(finalW({w0: 4880})) && lolos(finalW({w0: 4760})) && lolos(finalW({w0: 5040})) && !lolos(5060), 'lolos');

  // ---------- seeded sample data ----------
  let seed = opts.seed ?? 20261013;
  const rng = () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const R = (a, b) => a + rng() * (b - a);
  const W_LO = 4904, W_HI = 5040;                                  // passing cylinders weigh 4,904–5,04 kg: about 1 in 3 needs a plate (PLAT), the rest go OK
  function laneShares() {                                          // share of each PAS lane over the passing weights
    const sh = {OK: 0, PLAT: 0}; let n = 0;
    for (let g = W_LO; g <= W_HI; g += 2, n++) sh[laneOf(g)]++;
    for (const k in sh) sh[k] /= n; return sh;
  }
  console.assert(Math.abs(laneShares().PLAT - 1 / 3) < .02, 'PLAT is about a third of the passing cylinders');
  const kg = g => (g / 1000).toFixed(3).replace('.', ',');
  const pct = x => x.toFixed(1).replace('.', ',');
  const num = n => Math.round(n).toLocaleString('id-ID');
  const clock = (d = new Date()) => d.toLocaleTimeString('id-ID', {hour12: false}).replace(/\./g, ':');

  const PLANT = {code: 'UJB', name: 'BPT', area: 'Indonesia', plate: 'D', base: 1060, speed: 1.0};
  let DAY_TARGET = 1350;

  // BPT Petras Ujung Berung's own 14 stations (Jesse 2026-11-17), placed from the official "Peta Luasan Area Retester PT Patra
  // Trading Ujung Berung": only its workshop, 29,55 x 15,20 m (plan x -14.78..14.78 east, y -7.6..7.6 north; the office, Ruang
  // Las, TPS B3, compressor and Bak Chamber outside it are left out), the document's station names in process order. A STATIC
  // twin: building, machines, pins, station status and the day's counts, no moving cylinders (movement comes later).
  // Index = station number. key: stable role id (Workstation bpt_kunci); xy: plan point (m); yaw: the machine's turn;
  // ops: operators there; ring: floor ring radius.
  const ST = [
    {gone: true},                                                    // no station 0; kept so index = station number
    {key: 'bongkar', n: 'Bongkar Muat Tabung', auto: false, ops: 2, xy: [1.9, 6.8], ring: 0, src: 'Dok konveyor dinding utara · troli'},
    {key: 'seleksi', n: 'Seleksi Tabung', auto: false, ops: 1, xy: [0, 5.0], ring: .8, src: 'Meja seleksi · timbangan digital'},
    {key: 'evak', n: 'Evakuasi Tabung', auto: true, ops: 0, xy: [5.2, 6.7], ring: 0, src: 'Mesin evakuasi · cerobong buang'},
    {key: 'leak', n: 'Leak Test Awal', auto: true, ops: 0, xy: [2.9, 3.4], ring: 0, src: 'Bak leak test · sensor tekanan'},
    {key: 'valve', n: 'Open Valve', auto: true, ops: 0, xy: [7.75, 4.6], ring: .7, src: 'Mesin open valve · konveyor rol'},
    {key: 'vtest', n: 'Test Valve', auto: false, ops: 1, xy: [11.4, 6.7], ring: .8, src: 'Bangku test valve'},
    {key: 'hydro', n: 'Hydrostatic Test', auto: false, ops: 1, cam: 'CAM 1', xy: [14.0, 2.4], ring: 0, src: 'Panel hidrostatik dinding timur · CAM 1'},
    {key: 'blast', n: 'Sandblasting', auto: false, ops: 1, xy: [8.0, -1.0], ring: 0, src: 'Mesin sandblasting · konveyor masuk'},
    {key: 'pas', n: 'Penimbangan', auto: false, ops: 1, cam: 'CAM 2', xy: [11.0, -1.0], ring: .8, src: 'PERTA PAS · CAM 2 · chamber OCR · timbangan meja'},
    {key: 'las', n: 'Las', auto: false, ops: 2, xy: [11.0, -4.5], ring: 1.3, src: 'Meja las · plat balancer'},
    {key: 'stamp', n: 'Stamping', auto: false, ops: 1, xy: [11.6, 3.4], ring: 0, src: 'Meja stamping · foto'},
    {key: 'cat', n: 'Paint Booth', auto: false, ops: 2, xy: [0.5, -4.6], ring: 0, src: 'Paint booth · exhaust ke dinding selatan'},
    {key: 'pasang', n: 'Close Valve', auto: true, ops: 0, xy: [-8.7, 1.5], ring: 0, src: 'Mesin close valve · torsi meter'},
    {key: 'leak2', n: 'Leak Test Akhir', auto: true, ops: 0, xy: [-5.5, 6.0], ring: 0, src: 'Bak leak test akhir · sensor tekanan'},
  ];
  const K = Object.fromEntries(ST.flatMap((s, i) => s.key ? [[s.key, i]] : []));   // role -> station number
  let OPERATORS = ST.reduce((a, s) => a + (s.ops || 0), 0);
  console.assert(ST.length === 15 && Object.keys(K).length === 14 && OPERATORS === 12, '14 stations, 12 operators');
  const PARAMS = {
    bongkar: [['Alat', 'Troli tangan (§5.23)'], ['Dok', 'Dua konveyor rol di dinding utara: masuk dan keluar'], ['Muat', `Tabung lolos keluar lewat konveyor di samping ${ST[K.leak2].n}`]],
    seleksi: [['Dicatat', 'Nomor seri + timbang awal (Tabel 4.2 #2)'], ['Kelas', 'R1–R4 (§7.3)']],
    evak: [['Selesai bila', 'Manometer 0, diulang (§7.4)'], ['Kepala', '8 · tabung terbalik'], ['Buang', 'Cerobong vent di sisi barat mesin']],
    leak: [['Tekanan', '8 kg/cm² · terendam di bak test (§7.5)'], ['Dicek', 'Valve, las neck ring, las body']],
    valve: [['Mesin', 'Pembuka valve pneumatik (§5.8)'], ['Valve', `Ke ${ST[K.vtest].n} (stasiun ${K.vtest})`], ['Keluar', 'Konveyor rol ke selatan']],
    vtest: [['Tekanan', '12 kg/cm² · valve terendam (§7.7)'], ['Gagal', 'Valve afkir → diganti baru'], ['Soket', '6 (§5.9)']],
    hydro: [['Tekanan uji', '18,6 kg/cm² (§7.9)'], ['Tahan', '30 detik'], ['Batas pengembangan', '≤ 10 % (p²/p¹ × 100 %)'], ['Titik uji', '4 · sepanjang dinding timur'],
      ['Gagal uji', 'Afkir'], ['Bukti', 'CAM 1 · foto per tabung']],
    blast: [['Neck ring', 'Ditutup cap karet (§7.10)'], ['Lolos', 'Tanpa sisa cat'], ['Masuk', 'Konveyor rol dari barat']],
    pas: [['Resolusi', '0,002 kg (§5.14)'], ['Target berat', '5,000 kg'], ['Plat balancer', '0,05 kg · maks 4 (§7.14)'],
      ['Chamber OCR', 'Tabung diputar satu putaran · kamera baca NRP + tanggal produksi'],
      ['Jalur keluar', `OK → ${ST[K.stamp].n} · PLAT → ${ST[K.las].n} · AFKIR`], ['Bukti', 'CAM 2 · panorama tabung + foto timbangan']],
    las: [['Rumus plat', '⌊(5,000 − berat) ÷ 0,05⌋ · 0 jika ≥ 4,950 kg'], ['Las', '≥ 2 cm · juru las bersertifikat (§7.14)'], ['Meja', 'Meja las di sisi timur bengkel']],
    stamp: [['Kode', 'Bulan-tahun uji berikutnya + kode BPT'], ['Masa uji', '+5 tahun'], ['Bukti', 'Foto stempel'], ['Tanpa stempel', 'R2 (cat ulang saja)']],
    cat: [['Booth', 'Paint booth · tirai air · 2 juru cat'], ['Tebal cat', '≥ 40 µm (Tabel 4.2 #16)'], ['Exhaust', 'Ke dinding selatan'],
      ['Konveyor', 'Rel gantung bentuk O: dicat di booth, dikeringkan sampai palet dekat Close Valve']],
    pasang: [['Torsi', '11 Nm (Tabel 4.2 #19)'], ['Mesin', 'Pemasang valve pneumatik'], ['Konveyor', 'Rol utara–selatan, 6,4 m'], ['Valve', `Dari ${ST[K.vtest].n} (stasiun ${K.vtest})`]],
    leak2: [['Tekanan', '8 kg/cm² · terendam di bak test'], ['Dicek', 'Valve terpasang, las body'], ['Keluar', 'Konveyor dok keluar']],
  };
  const HASIL = {                                                  // the log line each station writes, with the standard's numbers (for when the twin moves)
    bongkar: () => 'Diterima dari SPBE',
    seleksi: () => 'Kelas R3 · seri terbaca',
    evak: () => 'Manometer 0',
    leak: () => '8 kg/cm² · tanpa bocor',
    valve: () => 'Valve dilepas',
    vtest: () => '12 kg/cm² · rapat',
    hydro: c => `18,6 kg/cm² · 30 dtk · p²/p¹ ${pct(c.exp)} %${c.exp > 10 ? ' · gagal' : ''}`,
    blast: () => 'Bersih',
    pas: (c, n) => `${kg(c.w0)} kg → ${n > 4 ? 'afkir' : n > 0 ? n + ' plat' : 'tanpa plat'}`,
    las: (c, n) => `${n} plat · ${kg(finalW(c))} kg`,
    stamp: () => 'Masa uji +5 tahun',
    cat: c => `${c.thick} µm (≥ 40)`,
    pasang: () => 'Torsi 11 Nm',
    leak2: () => '8 kg/cm² · tanpa bocor',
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
  scene.fog = new THREE.Fog('#e9eef8', 200, 420);
  const camera = new THREE.PerspectiveCamera(35, 1, 1, 1000);   // near 1 m keeps the floor decals free of z-fighting
  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true; controls.maxPolarAngle = 1.25; controls.minDistance = 5; controls.maxDistance = 180;
  scene.add(new THREE.HemisphereLight('#ffffff', '#c6d2ea', 1.25));
  const sun = new THREE.DirectionalLight('#ffffff', 1.7);
  sun.castShadow = true; sun.shadow.mapSize.set(3072, 3072);
  Object.assign(sun.shadow.camera, {left: -30, right: 30, top: 30, bottom: -30, near: 1, far: 140});   // the 29,55 × 15,20 m workshop and round it
  sun.shadow.bias = -0.0005;
  scene.add(sun, sun.target);

  const V = (x, y, z) => new THREE.Vector3(x, y, z);
  const M = (c, o = {}) => new THREE.MeshStandardMaterial({color: c, roughness: .8, metalness: .03, ...o});
  const mat = {
    white: M('#fbfcff'), wall: M('#9bc53d'), blue: M('#0455b5'), blue2: M('#2f6fd6'), frame: M('#cdd8ec'),
    dark: M('#1e2534'), steel: M('#b9c0cb', {metalness: .5, roughness: .35}),
    dkgreen: M('#2f5e43'), booth: M('#c9cfb0'), rack: M('#3f8a52'),
    orange: M('#e8642a'), skin: M('#e7c3a0'), slab: M('#dfe3e6'), ground: M('#e2e8f3'), pad: M('#ebf0f8'), road: M('#d0d8e6'),
    tree: M('#8fd3a5', {flatShading: true}), trunk: M('#c2ab8f'), red: M('#e5262b'), door: M('#c8282c'), shelf: M('#8fa9c9'),
    cyl: M('#ffffff', {roughness: .45}), cylOld: M('#8e9c64', {roughness: .45}), cylBare: M('#9aa3ad', {roughness: .45}), cylNew: M('#a6d93b', {roughness: .45}),
    screen: M('#0d3a7a', {emissive: '#1d5fc0', emissiveIntensity: .7}),
    tank: M('#c9d3e3', {metalness: .3, roughness: .4}), pit: M('#4a5262', {roughness: .9}), meter: M('#f2c230'),
    camLed: new THREE.MeshBasicMaterial({color: '#e5262b'}), led: new THREE.MeshBasicMaterial({color: '#ff3b30'}),
    green: M('#196641'), brass: M('#c9a24a', {metalness: .6}), drum: M('#1f4f99'),
    water: M('#5fa8d8', {transparent: true, opacity: .5, depthWrite: false, roughness: .15}),
    // the paint booth's panels see-through, so the painting inside shows from the overview (Samuel 2026-12-03: "yg ketutup di belakang")
    kaca: M('#dfe8d2', {transparent: true, opacity: .28, depthWrite: false, roughness: .2}),
    kabut: M('#a6d93b', {transparent: true, opacity: .35, depthWrite: false}),   // the spray gun's paint mist
    lampu: M('#ffffff', {emissive: '#ffffff', emissiveIntensity: 1.2}),            // the OCR chamber's LED bars
    chamber: M('#2b3445', {roughness: .6}),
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
  const C_OLD = new THREE.Color('#8e9c64'), C_BARE = new THREE.Color('#9aa3ad'), C_NEW = new THREE.Color('#a6d93b');

  // ---------- plan (the official site plan's workshop, 29,55 x 15,20 m; plan x,y → three x,-z). Only the roller conveyors it shows. ----------
  const BELT = .55, W = .52, HX = 14.78, HY = 7.6;                 // HX, HY: the workshop's half extents
  const B = (x, y, h = BELT) => V(x, h, -y);
  class Path {
    constructor(pts, opt = {}) {
      const h = opt.h ?? BELT; this.p = pts.map(([x, y]) => B(x, y, h)); Object.assign(this, opt);
    }
  }
  const PATHS = {
    masuk: new Path([[1.9, HY + 1.8], [1.9, 6.2]]),                 // dock conveyor in, through the north wall (Bongkar Muat)
    keluar: new Path([[-4.1, 6.0], [-4.1, HY + 1.8]]),              // dock conveyor out, beside Leak Test Akhir
    leak: new Path([[2.9, 4.7], [2.9, 2.1]]),                       // through the Leak Test Awal bak
    valve: new Path([[7.75, 5.4], [7.75, 0]]),                      // under the Open Valve machine, then south toward the sandblast
    blast: new Path([[3.9, -1.1], [6.4, -1.1]]),                    // the sandblast's inlet, west to east
    hydro: new Path([[13.55, 7.2], [13.55, -2.4]]),                 // the roller bed along the east wall, beside the test points
    pasang: new Path([[-8.7, 7.3], [-8.7, 1.0]]),                   // Close Valve's long north-south roller conveyor
    leak2: new Path([[-5.5, 7.1], [-5.5, 4.9]]),                    // through the Leak Test Akhir bak
  };
  // the paint line's overhead hanger loop on posts, back from the first twin (Samuel 2026-12-03: "rel painting2 di gantung",
  // an O with small (0.4 m) corners, a little past Close Valve (13) on the west, well clear of the sandblast (8), never over the Tabung
  // Hasil Pengecatan pallets): a rounded rectangle x -10.0..3.6, y -4.6..-1.7, its north leg just south of those pallets. The
  // tabung ride it counter-clockwise: east through the paint booth under its roof on the south leg, green ones drying back
  // west along the north leg, off at the pallets (empty hooks there), grey ones hung again west of them and down the west end.
  // Not on the site plan (it draws only the booth). Counter-clockwise, so outside (the posts) is to the right of the way it runs.
  const RAIL_Y = 2.4, HANG_Y = 2.25;
  const LOOP = (([x0, y0, x1, y1], r) => [[x1 - r, y0 + r, -90], [x1 - r, y1 - r, 0], [x0 + r, y1 - r, 90], [x0 + r, y0 + r, 180]]
    .flatMap(([cx, cy, a0]) => Array.from({length: 7}, (_, i) => { const a = (a0 + i * 15) * Math.PI / 180; return [cx + r * Math.cos(a), cy + r * Math.sin(a)]; })))([-10.0, -4.6, 3.6, -1.7], .4);
  const STXY = ST.map(s => s.xy || [0, 0]);
  const STPOS = STXY.map(([x, y]) => B(x, y, 0));
  // bak test: a tank sunk in a floor pit round the conveyor, its rim just under the bed, water just under the rim, ±TANK along the line;
  // a lift cradle at the stop (static here), short bridges of bed from each tank end to it (±CRADLE)
  const DIP = new Set([K.leak, K.leak2]), TANK = 1.0, CRADLE = .27, RIM = BELT - .06, WATER = RIM - .04;
  const HOLE = {stencilWrite: true, stencilFunc: THREE.NotEqualStencilFunc, stencilRef: 1};   // floor layers skip the pixels a pit opening marked
  Object.assign(mat.slab, HOLE); Object.assign(mat.pad, HOLE); Object.assign(mat.ground, HOLE);

  // ---------- world ----------
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(1400, 1000), mat.ground);
  ground.rotation.x = -Math.PI / 2; ground.position.y = -.17; ground.receiveShadow = true; scene.add(ground);
  const unitBox = new THREE.BoxGeometry(1, 1, 1), rollerGeo = new THREE.CylinderGeometry(1, 1, 1, 6).rotateZ(Math.PI / 2);
  const PARTS = {roller: [rollerGeo, mat.steel], railG: [unitBox, M('#3f8a52')], ohrail: [unitBox, M('#2b2f38')], ohpost: [unitBox, M('#56607a')]};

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
  Object.assign(TEX, {
    vtest: teks(512, 140, '#ffffff', '#196641', [['TEST VALVE', 90, 72]]),
    hydro: teks(1024, 128, '#ffffff', '#0455b5', [['HYDROSTATIC TEST', 96, 66]]),
    balancer: teks(512, 140, '#e5262b', '#ffffff', [['BALANCER', 96, 72]]),
    stamp: teks(512, 140, '#ffffff', '#111111', [['STAMPING', 96, 72]]),
    booth: teks(512, 140, '#ffffff', '#111111', [['PAINT BOOTH', 90, 72]]),
    ocr: teks(512, 140, '#0455b5', '#ffffff', [['CHAMBER OCR', 88, 72]]),
    exit: teks(512, 200, '#1a9e4b', '#ffffff', [['EXIT', 130, 104]]),
  });
  if (typeof data === 'undefined' || !data) {         // standalone: the board PNG is painted for another BPT; Desk paints the BPT's own
    const nama = PLANT.name.toUpperCase().replace(/^PT /, 'PT. ');
    TEX.bpt = teks(1000, 300, '#ffffff', '#000000', [[nama, 60, 58, 900], ['BENGKEL PEMELIHARAAN TABUNG LPG 3 KG', 34, 118, 700], ['( RETEST, REPAIR & REPAINT PLANT )', 34, 164, 700],
      [`BPT-${PLANT.code} · NO. NIR : X.X.XXXXXX`, 30, 214, 700], [PLANT.area, 30, 260, 700]]);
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

  // ---------- a BPT ----------
  const dummy = new THREE.Object3D();
  class Site {
    constructor(def) {
      Object.assign(this, def);
      this.group = new THREE.Group(); scene.add(this.group);
      this.pick = []; this.stations = []; this.cradle = {};
      this.pExp = R(.004, .009); this.pW = R(.008, .018);
      // today's sample numbers, from ONE set of figures: base cylinders passed, the PAS lanes, the uji tekan's rejects
      const b = this.base, sh = laneShares();
      this.lanes = {OK: Math.round(b * sh.OK)}; this.lanes.PLAT = b - this.lanes.OK;
      this.lanes.AFKIR = Math.round(b * this.pW / (1 - this.pW));
      const pasN = b + this.lanes.AFKIR;
      this.hydroAfkir = Math.round(pasN * this.pExp / (1 - this.pExp));
      // 'Diproses hari ini' per station (the PAS is the sum of its lanes); upstream stations ran a few ahead, and up to the hydro also saw its rejects
      this.seedCount = ST.map((_, k) => k === K.las ? this.lanes.PLAT : k > K.las ? b - (k - K.las) * 4 : k === K.pas ? 0
        : pasN + (K.pas - k) * 3 + (k <= K.hydro ? this.hydroAfkir : 0));
      this.recentAfkir = [];
      this.buildShell(); this.buildLine();
    }
    buildShell() {
      const g = this.group, P0 = (x, y) => B(x, y, 0);
      const at = (x, y, w, h, d, m, yb = 0) => { const p = P0(x, y); return box(w, h, d, m, p.x, yb, p.z, g); };   // box at plan (x, y): w along x, d along y
      box(64, .02, 44, mat.pad, 0, -.16, 0, g).castShadow = false;
      const slab = box(2 * HX + .3, .16, 2 * HY + .3, mat.slab, 0, -.16, 0, g); slab.castShadow = false; this.pick.push(slab);   // clicking the floor deselects
      // the workshop, lime green walls: tall on the north and east, low on the south and west so the plant stays in view. The north
      // wall has the plan's three openings: the two dock conveyors and the EXIT door, the only way out (Jesse 2026-11-17)
      const GAP = [[1.35, 2.45], [-4.65, -3.55], [-1.6, -.4]];       // in-dock, out-dock, EXIT
      const cuts = [-HX - .15, ...GAP.flat().sort((a, b) => a - b), HX + .15];
      for (let i = 0; i < cuts.length; i += 2) at((cuts[i] + cuts[i + 1]) / 2, HY, cuts[i + 1] - cuts[i], 5, .3, mat.wall);
      for (const [x0, x1] of GAP) at((x0 + x1) / 2, HY, x1 - x0, 2.6, .3, mat.wall, 2.4);   // lintels
      at(HX, 0, .3, 5, 2 * HY + .3, mat.wall);
      at(0, -HY, 2 * HX + .3, 1.2, .3, mat.wall); at(-HX, 0, .3, 1.2, 2 * HY + .3, mat.wall);
      // EXIT: a red door in its opening, the green sign over it on both faces
      for (const x of [-1.6, -.4]) at(x, HY, .1, 2.4, .32, mat.dark);
      at(-1.0, HY + .02, 1.1, 2.3, .06, mat.door);
      for (const yaw of [0, Math.PI]) board(g, TEX.exit, .9, .35, B(-1.0, HY + (yaw ? .18 : -.18), 2.75), yaw);
      // the BPT name board (§4.3.14 p.38) and the safety board (Lampiran 1.2 p.92) on the north wall's inner face
      board(g, TEX.bpt, 4, 1.2, B(8.6, HY - .17, 3.7), 0, mat.green);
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
        const s = new THREE.Mesh(new THREE.PlaneGeometry(13, 1.625), new THREE.MeshBasicMaterial({map: t}));
        s.position.copy(B(14.61, 0, 3.8)); s.rotation.y = -1.5708; g.add(s);
      }
      board(g, TEX.safety, 2.21, 1.82, B(-11.5, HY - .17, 2.6), 0);
      const apar = (x, y, yaw) => {                  // APAR DCP on the floor, its triangle sign on a post above it, facing into the hall
        const p = P0(x, y), f = V(Math.sin(yaw), 0, Math.cos(yaw));
        cyl(.09, .55, mat.red, p.x, 0, p.z, g); cyl(.03, .08, mat.dark, p.x, .55, p.z, g);
        const q = p.clone().addScaledVector(f, -.14); box(.05, 2.2, .05, mat.dark, q.x, 0, q.z, g);
        board(g, TEX.apar, .35, .3, q.clone().addScaledVector(f, .03).setY(2.0), yaw, mat.white);
      };
      apar(-14.4, -2.0, Math.PI / 2); apar(14.4, -5.5, -Math.PI / 2); apar(-.1, 7.2, 0); apar(-6.0, -7.2, Math.PI); apar(9.6, 7.2, 0);
      { // the wall exhaust fan on the east wall's south end, back from the first twin (Samuel 2026-12-03; not on the site plan)
        const f = new THREE.Group(), p = P0(14.5, -6.8); f.position.set(p.x, 2.4, p.z);
        f.add(new THREE.Mesh(new THREE.CylinderGeometry(.5, .5, .18, 24).rotateZ(Math.PI / 2), mat.dark));
        for (let i = 0; i < 3; i++) { const b = new THREE.Mesh(new THREE.BoxGeometry(.04, .8, .14), mat.steel); b.rotation.x = i * Math.PI / 3; b.position.x = -.1; f.add(b); }
        g.add(f);
      }
      for (let t = 0; t < 70; t++) {
        const x = R(-48, 48), z = R(-40, 40);
        if (x > -20 && x < 20 && z > -14 && z < 12) continue;                   // the workshop and its surroundings
        trees.push([x, z, R(.7, 1.25)]);
      }
    }
    buildLine() {
      const g = this.group, bag = {};
      const put = (key, pos, yaw, sx, sy, sz) => { dummy.position.copy(pos); dummy.rotation.set(0, yaw, 0); dummy.scale.set(sx, sy, sz); dummy.updateMatrix(); (bag[key] ||= []).push(dummy.matrix.clone()); };
      const piece = (a, b) => {                       // one straight roller conveyor; over a bak test it bridges the tank up to the lift cradle (gap ±CRADLE)
        const dir = b.clone().sub(a), L0 = dir.length(); dir.normalize();
        const A = a.clone().addScaledVector(dir, -W / 2), L = L0 + W;
        const yaw = Math.atan2(dir.x, dir.z), side = V(dir.z, 0, -dir.x);
        const mids = [...DIP].flatMap(k => { const q = STPOS[k].clone().setY(A.y).sub(A), s = q.dot(dir); return q.addScaledVector(dir, -s).length() < .1 && s > 0 && s < L ? [s] : []; });
        const near = (s, r) => mids.some(m => Math.abs(s - m) < r), cuts = mids.map(m => [m - CRADLE, m + CRADLE]);
        let runs = [[0, L]];
        for (const [c0, c1] of cuts) runs = runs.flatMap(([r0, r1]) => [[r0, Math.min(r1, c0)], [Math.max(r0, c1), r1]].filter(([u, v]) => v > u));
        for (const [r0, r1] of runs) {
          const m = A.clone().addScaledVector(dir, (r0 + r1) / 2), l = r1 - r0;
          for (const sg of [-1, 1]) put('railG', m.clone().addScaledVector(side, sg * (W / 2 + .03)).setY(BELT - .01), yaw, .05, .1, l);
        }
        for (let s = .08; s < L; s += .15) if (!near(s, CRADLE)) put('roller', A.clone().addScaledVector(dir, s).setY(BELT - .03), yaw, W - .04, .028, .028);
        for (const sg of [-1, 1]) for (let s = .2; s < L; s += 1.4) if (!near(s, TANK + .2)) put('railG', A.clone().addScaledVector(dir, s).addScaledVector(side, sg * W / 2).setY((BELT - .06) / 2), yaw, .05, BELT - .06, .05);
      };
      for (const P of Object.values(PATHS)) for (let i = 1; i < P.p.length; i++) piece(P.p[i - 1], P.p[i]);
      // the hanger loop (LOOP): rail segments, then posts every 3.4 m and hooks every 0.6 m by distance along the whole O.
      // No post inside the booth, over the pallets or on the sandblast inlet; no tabung over the pallets (they come off there).
      const hangs = [], n = LOOP.length, seg = [];
      const diBooth = (x, y) => x > -.9 && x < 1.85 && y > -6 && y < -3.2;
      const diPalet = (x, y) => x > -7.7 && x < -5.3 && y > -2.0 && y < 2.1;   // over or beside the pallets: where they come off
      const diInlet = (x, y) => x > 3.4 && y > -1.6 && y < -.6;
      for (let i = 0, s0 = 0; i < n; i++) {
        const a = B(...LOOP[i], RAIL_Y), b = B(...LOOP[(i + 1) % n], RAIL_Y), L = a.distanceTo(b), dir = b.clone().sub(a).normalize(), yaw = Math.atan2(dir.x, dir.z);
        put('ohrail', a.clone().add(b).multiplyScalar(.5), yaw, .08, .08, L + .02);
        seg.push({a, dir, yaw, s0, L}); s0 += L;
      }
      const total = seg.reduce((t, q) => t + q.L, 0);
      const at = s => { const q = seg.find(q => s < q.s0 + q.L) || seg[n - 1]; return [q.a.clone().addScaledVector(q.dir, s - q.s0), q]; };
      for (let s = 1.0; s < total; s += 3.4) {
        const [p, q] = at(s), out = V(-q.dir.z, 0, q.dir.x), r = p.clone().addScaledVector(out, .45);   // right of the way: outside
        if (diBooth(r.x, -r.z) || diPalet(r.x, -r.z) || diInlet(r.x, -r.z)) continue;
        put('ohpost', r.clone().setY(RAIL_Y / 2 + .05), q.yaw, .08, RAIL_Y + .1, .08);
        put('ohpost', p.clone().addScaledVector(out, .22).setY(RAIL_Y + .07), q.yaw, .5, .05, .05);
      }
      for (let s = .3, i = 0; s < total; s += .6, i++) {
        const [p] = at(s), x = p.x, y = -p.z;
        put('ohrail', p.clone().setY(HANG_Y + .1), 0, .02, .2, .02);
        if (i % 5 === 4 || diPalet(x, y)) continue;                               // the odd empty hook; none over the pallets
        hangs.push([p, x < .5 && !(y > -2.0 && x > -7.7) ? C_BARE : C_NEW]);       // grey from the pallets round the west end into the booth, green after it
      }
      for (const [key, list] of Object.entries(bag)) {
        const im = new THREE.InstancedMesh(PARTS[key][0], PARTS[key][1], list.length);
        list.forEach((m, i) => im.setMatrixAt(i, m)); im.castShadow = key !== 'roller'; im.receiveShadow = true; g.add(im);
      }
      const hung = new THREE.InstancedMesh(cylGeo, mat.cyl, hangs.length);      // hung upside down by the foot ring, valves off (Open Valve)
      hangs.forEach(([p, c], i) => { dummy.position.copy(p).setY(HANG_Y); dummy.rotation.set(Math.PI, i * 1.7, 0); dummy.scale.set(1, 1, 1); dummy.updateMatrix(); hung.setMatrixAt(i, dummy.matrix); hung.setColorAt(i, c); });
      hung.castShadow = true; g.add(hung);
      ST.forEach((s, k) => this.stations.push(s.gone ? null : this.buildStation(k)));
    }
    buildStation(k) {
      const g = new THREE.Group(), s = ST[k], [sx, sy] = STXY[k];
      g.position.copy(STPOS[k]); g.rotation.y = s.yaw || 0;
      const local = (x, y) => B(x, y, 0).sub(STPOS[k]).applyAxisAngle(V(0, 1, 0), -g.rotation.y);   // plan point -> this station's frame
      const swap = Math.abs(Math.sin(g.rotation.y)) > .5;
      const P = (x, y, w, h, d, m, yb = 0) => { const p = local(x, y); return box(swap ? d : w, h, swap ? w : d, m, p.x, yb, p.z, g); };   // box at plan (x, y): w along plan x, d along plan y
      const rect = (x0, y0, x1, y1, h, m, yb = 0) => P((x0 + x1) / 2, (y0 + y1) / 2, Math.abs(x1 - x0), h, Math.abs(y1 - y0), m, yb);
      const PC = (x, y, r, h, m, yb = 0) => { const p = local(x, y); return cyl(r, h, m, p.x, yb, p.z, g); };
      const man = (x, y, face) => { const p = local(x, y), m = person(g, p.x, p.z); if (face !== undefined) m.rotation.y = face - g.rotation.y; return m; };   // face: plan heading (0 east, π/2 north)
      const tbg = (x, y, h, m, {flip = false, valve = true} = {}) => {   // one tabung at plan (x, y), base at h (upside down: its foot at h + .81)
        const p = local(x, y), o = new THREE.Group(); o.position.set(p.x, h, p.z); o.rotation.x = flip ? Math.PI : 0;
        const c = new THREE.Mesh(cylGeo, m); c.castShadow = true; o.add(c);
        if (valve) o.add(new THREE.Mesh(valveGeo, mat.brass));
        g.add(o); return o;
      };
      const gauge = (x, y, h, yaw = 0) => {          // a round pressure gauge, face toward plan heading yaw (0 = south), red needle
        const p = local(x, y), o = new THREE.Group(); o.position.set(p.x, h, p.z); o.rotation.y = yaw - g.rotation.y;
        o.add(new THREE.Mesh(new THREE.CylinderGeometry(.075, .075, .03, 18).rotateX(Math.PI / 2), mat.white));
        const n = new THREE.Mesh(new THREE.BoxGeometry(.012, .06, .01), mat.led); n.position.set(.015, .015, .02); n.rotation.z = -.6; o.add(n);
        g.add(o); return o;
      };
      const ring = (r0, r1, color, op) => {
        const m = new THREE.Mesh(new THREE.RingGeometry(r0, r1, 48), new THREE.MeshBasicMaterial({color, transparent: !!op, opacity: op || 1, ...HOLE}));
        m.rotation.x = -Math.PI / 2; m.position.y = .014; g.add(m);
      };
      const col = s.auto ? COL.auto : COL.manual, r = s.ring;
      if (r) { ring(r, r * 1.15, col); const d = new THREE.Mesh(new THREE.CircleGeometry(r, 40), new THREE.MeshBasicMaterial({color: col, transparent: true, opacity: .14, ...HOLE})); d.rotation.x = -Math.PI / 2; d.position.y = .01; g.add(d); }
      if (s.cam && r) ring(r * 1.2, r * 1.27, COL.cam);
      const area = (x0, y0, x1, y1) => {             // the plan's outlined area: a thin floor line in the station's colour (the yellow boxes of the document)
        for (const [a, b, c, d] of [[x0, y0, x1, y0], [x0, y1, x1, y1], [x0, y0, x0, y1], [x1, y0, x1, y1]]) {
          const m = new THREE.Mesh(new THREE.PlaneGeometry(Math.max(Math.abs(c - a), .06), Math.max(Math.abs(d - b), .06)), new THREE.MeshBasicMaterial({color: col, ...HOLE}));
          m.rotation.x = -Math.PI / 2; m.position.copy(local((a + c) / 2, (b + d) / 2)).setY(.012); m.rotation.z = -g.rotation.y; g.add(m);
        }
      };
      const camPost = (x, y, lx, ly) => {           // an audit camera on a post, the box turned toward (lx, ly), its LED blinking
        P(x, y, .08, 2.4, .08, mat.dark); P(x + lx * .15, y + ly * .15, .3, .2, .2, mat.dark, 2.35);
        const led = new THREE.Mesh(new THREE.SphereGeometry(.05, 8, 6), mat.camLed), p = local(x + lx * .32, y + ly * .32); led.position.set(p.x, 2.48, p.z); g.add(led);
      };
      const bak = n => {                             // bak test (§5.6): water tank sunk in a floor pit round the conveyor, lift cradle at the stop, n plunger heads, gauge board at 8 kg/cm²
        const X = .6, PIT = -.55, PX = X + .13, PZ = TANK + .13, FX = .85, FZ = TANK + .2;   // tank side walls ±X; pit opening ±PX × ±PZ; frame posts ±FX × ±FZ
        const mask = new THREE.Mesh(new THREE.PlaneGeometry(2 * PX, 2 * PZ), new THREE.MeshBasicMaterial({colorWrite: false, depthWrite: false, stencilWrite: true, stencilRef: 1, stencilZPass: THREE.ReplaceStencilOp}));
        mask.rotation.x = -Math.PI / 2; mask.position.y = .002; mask.renderOrder = -1; g.add(mask);                 // cuts the opening out of slab, pad and ground (HOLE)
        for (const sg of [-1, 1]) {
          box(.04, -PIT, 2 * PZ + .08, mat.pit, sg * (PX + .02), PIT, 0, g); box(2 * PX, -PIT, .04, mat.pit, 0, PIT, sg * (PZ + .02), g);   // pit walls
          box(.08, .03, 2 * PZ + .16, mat.meter, sg * (PX + .08), 0, 0, g); box(2 * PX, .03, .08, mat.meter, 0, 0, sg * (PZ + .08), g);       // yellow pit edge
          box(.06, RIM - PIT, 2 * TANK + .06, mat.tank, sg * X, PIT, 0, g); box(2 * X, RIM - PIT, .06, mat.tank, 0, PIT, sg * TANK, g);       // tank walls, solid up to the rim
        }
        box(2 * PX + .08, .04, 2 * PZ + .08, mat.pit, 0, PIT - .04, 0, g); box(2 * X, .06, 2 * TANK, mat.tank, 0, PIT, 0, g);   // pit floor, tank floor
        const w = new THREE.Mesh(new THREE.PlaneGeometry(2 * X - .06, 2 * TANK - .06), mat.water); w.rotation.x = -Math.PI / 2; w.position.y = WATER; g.add(w);
        for (const z of [-FZ, 0, FZ]) for (const x of [-FX, FX]) box(.09, 2.05, .09, mat.rack, x, 0, z, g);
        for (const x of [-FX, FX]) box(.1, .1, 2 * FZ + .1, mat.rack, x, 1.95, 0, g);
        for (const z of [-FZ, 0, FZ]) box(2 * FX + .1, .05, .05, mat.rack, 0, 1.98, z, g);
        for (let i = 0; i < n; i++) { const z = (i - Math.floor(n / 2)) * .3; box(.08, .5, .08, mat.steel, 0, 1.45, z, g); box(.07, .04, .07, mat.brass, 0, 1.41, z, g); }
        box(.04, .5, .7, mat.white, FX + .14, 1.1, .6, g); box(.05, .06, .3, mat.red, FX + .16, 1.32, .6, g);   // gauge board, needle at 8
        const cr = this.cradle[k] = new THREE.Group(); g.add(cr);                       // lift cradle: plate level with the bed, side arms up to sleeves on the guides
        box(W, .04, 2 * CRADLE - .04, mat.steel, 0, BELT - .04, 0, cr);
        for (const sg of [-1, 1]) {
          box(.21, .04, .06, mat.steel, sg * .355, BELT - .04, 0, cr); box(.05, 1.05, .05, mat.steel, sg * .45, BELT - .04, 0, cr);
          box(.4, .05, .05, mat.steel, sg * .65, BELT + .96, 0, cr); box(.13, .22, .13, mat.dark, sg * FX, BELT + .87, 0, cr);
        }
        for (const [x, z] of [[-.28, -.55], [.27, .58], [-.25, .6]]) { const c = new THREE.Mesh(cylGeo, mat.cylOld), v = new THREE.Mesh(valveGeo, mat.brass); c.position.set(x, -.38, z); v.position.copy(c.position); g.add(c, v); }
        return 2.35;
      };
      const press = (o = g) => {                     // pneumatic valve machine over its roller conveyor (local z along the line): green frame, ram, head
        for (const x of [-.44, .44]) box(.1, 2.25, .12, mat.rack, x, 0, 0, o);
        box(.98, .16, .22, mat.rack, 0, 2.1, 0, o);
        cyl(.11, .55, mat.steel, 0, 1.55, 0, o); cyl(.03, .2, mat.steel, 0, 1.38, 0, o); box(.16, .05, .16, mat.dark, 0, 1.36, 0, o);
        box(.3, .5, .2, mat.white, .66, .95, 0, o); box(.22, .1, .02, mat.screen, .66, 1.3, -.11, o);   // control box
        return 2.5;
      };
      const di = (x, y) => { const o = new THREE.Group(); o.position.copy(local(x, y)); g.add(o); return o; };   // a sub-frame at plan (x, y)
      const stack = (x, y, m, valve = true) => {    // a pallet of 24 tabung in two layers
        const p = local(x, y); box(2.0, .12, 1.5, M('#b98d5a'), p.x, 0, p.z, g);
        const ims = [new THREE.InstancedMesh(cylGeo, m, 24), ...(valve ? [new THREE.InstancedMesh(valveGeo, mat.brass, 24)] : [])], m4 = new THREE.Matrix4();
        for (let i = 0; i < 24; i++) { m4.makeTranslation(p.x - .675 + (i % 4) * .45, .12 + Math.floor(i / 12) * .8, p.z - .45 + Math.floor(i / 4) % 3 * .45); ims.forEach(im => im.setMatrixAt(i, m4)); }
        ims[0].castShadow = true; g.add(...ims);
      };
      const troli = (x, y, f, m) => {                // an operator pushing a hand troli with one tabung (§5.23)
        man(x, y, f); const c = Math.cos(f), sn = Math.sin(f);
        P(x + c * .55, y + sn * .55, .45, .04, .45, mat.steel); P(x + c * .75, y + sn * .75, .04, 1.15, .04, mat.dark);
        if (m) tbg(x + c * .55, y + sn * .55, .04, m);
      };
      let top = 2.3;
      switch (s.key) {
        case 'bongkar': {                            // the north wall's two dock conveyors: tabung come in on the east one, leave on the west one
          for (const y of [8.9, 8.1, 7.0, 6.5]) tbg(1.9, y, BELT, mat.cylOld);
          for (const y of [6.7, 7.3, 8.6]) tbg(-4.1, y, BELT, mat.cylNew);
          troli(1.0, 6.2, -Math.PI / 2, mat.cylOld); troli(-3.3, 5.4, Math.PI / 2, mat.cylNew);
          top = 2.2; break;
        }
        case 'seleksi': {                            // green X-braced rack with a shelf, a tabung on top, a scale; the Tabung Kusam pallets beside it (Tabel 4.2 #2)
          for (const x of [sx - .5, sx + .5]) for (const y of [sy - .25, sy + .25]) P(x, y, .06, 1.2, .06, mat.rack);
          for (const h of [.5, 1.15]) P(sx, sy, 1.06, .05, .56, mat.rack, h);
          for (const a of [-.55, .55]) { const b = P(sx, sy + .25, 1.12, .04, .03, mat.rack, .58); b.rotation.z = a; }
          tbg(sx - .2, sy, 1.2, mat.cylOld); tbg(sx + .25, sy, .55, mat.cylOld);
          P(sx + 1.0, sy, .5, .1, .5, mat.white); P(sx + 1.0, sy - .2, .2, .12, .04, mat.screen, .1);   // floor scale
          man(sx + .2, sy - .75, Math.PI / 2);
          stack(sx - 2.0, sy + .2, mat.cylOld); stack(sx - 2.0, sy - 1.5, mat.cylOld);
          top = 1.9; break;
        }
        case 'evak': {                               // the 8-head evacuation machine on a green table, tabung upside down, vent tubes to the stack on its west side (§7.4)
          rect(4.3, 6.0, 6.2, 7.4, .06, mat.rack, .75);
          for (const x of [4.35, 6.15]) for (const y of [6.05, 7.35]) P(x, y, .08, 2.3, .08, mat.rack);
          for (const y of [6.05, 7.35]) P(5.25, y, 1.9, .08, .08, mat.rack, 2.22);
          for (const y of [6.35, 7.05]) for (let i = 0; i < 4; i++) {
            const x = 4.6 + i * .45;
            tbg(x, y, .81 + .81, mat.cylOld, {flip: true});
            PC(x, y, .05, .45, mat.steel, 1.65); P(x, y, .14, .05, .14, mat.dark, 1.62);   // pneumatic head on the tabung's foot
            gauge(x, y - .2, 2.0);
            PC(x + .12, y, .03, .35, mat.steel, 2.1);                                     // vent tube up to the header
          }
          P(4.95, 6.7, 2.0, .07, .07, mat.steel, 2.45); P(5.25, 6.7, .07, .07, 1.0, mat.steel, 2.45);
          PC(3.4, 6.7, .14, 5.6, mat.steel); PC(3.4, 6.7, .21, .08, mat.dark, 5.6);    // vent stack (the plan's mark west of the machine)
          for (const [dx, dy] of [[-.3, -.3], [.3, -.3], [-.3, .3], [.3, .3]]) P(3.4 + dx, 6.7 + dy, .06, 1.2, .06, mat.dark);
          P(3.4, 6.7, .7, .06, .7, mat.dark, 1.2);
          P(3.95, 6.7, 1.0, .07, .07, mat.steel, 2.45);                                   // header into the stack
          P(6.45, 6.2, .3, 1.2, .25, mat.white); P(6.45, 6.07, .2, .14, .02, mat.screen, .9);   // control box
          top = 2.8; break;
        }
        case 'leak': top = bak(4); break;
        case 'leak2': top = bak(4); break;
        case 'valve': {
          top = press(); tbg(sx, sy, BELT, mat.cylOld);
          for (const y of [3.0, 2.0, 1.0]) tbg(7.75, y, BELT, mat.cylOld, {valve: false});
          break;
        }
        case 'pasang': {                             // Close Valve: the machine at the north end of its long conveyor, painted tabung waiting along it
          const o = di(-8.7, 6.6); press(o);
          P(-7.45, 7.0, 1.2, 1.3, .8, mat.white); P(-7.45, 6.58, .5, .25, .02, mat.screen, 1.0);   // the machine's cabinet, torque readout 11 Nm
          tbg(-8.7, 6.6, BELT, mat.cylNew);
          for (const y of [5.6, 4.6, 3.6, 2.6, 1.6]) tbg(-8.7, y, BELT, mat.cylNew, {valve: false});
          man(-7.9, 5.6, Math.PI);
          stack(-6.5, 1.2, mat.cylNew, false); stack(-6.5, -.5, mat.cylNew, false);        // Tabung Hasil Pengecatan, waiting for it
          top = 2.5; break;
        }
        case 'vtest': {                              // TEST VALVE bench: green table, red manifold with 6 sockets, gauge (§5.9)
          P(sx, sy + .4, 1.5, .78, .7, mat.rack);
          P(sx, sy + .5, 1.1, .12, .16, mat.red, .78);
          for (let i = 0; i < 6; i++) PC(sx - .45 + i * .18, sy + .5, .03, .1, mat.brass, .9);
          P(sx + .65, sy + .62, .04, .5, .04, mat.dark, .78); gauge(sx + .65, sy + .6, 1.32);
          board(g, TEX.vtest, .9, .25, local(sx - .2, sy + .72).setY(1.2), 0, mat.white);
          man(sx, sy - .35, Math.PI / 2); top = 1.8; break;
        }
        case 'hydro': {                              // HYDROSTATIC TEST panel on the east wall: 4 gauges with timers, hoses to 4 test points beside the roller bed (§5.10, §7.9)
          rect(14.55, -.1, 14.65, 3.6, 1.5, mat.white, .8);
          board(g, TEX.hydro, 3.0, .38, local(14.52, 1.75).setY(2.05), -Math.PI / 2);
          for (const y of [.35, 1.25, 2.15, 3.05]) {
            gauge(14.52, y, 1.5, -Math.PI / 2); P(14.53, y, .03, .14, .3, mat.dark, 1.15); P(14.51, y, .01, .06, .2, mat.led, 1.19);   // gauge, timer
            P(14.5, y + .1, .03, .85, .03, mat.dark); P(14.3, y + .1, .45, .03, .03, mat.dark);   // hose down the wall and to the test point
            P(14.05, y, .45, .5, .45, mat.steel); tbg(14.05, y, .5, mat.cylOld, {valve: false});
          }
          for (const y of [5.6, 4.7, -.9, -1.8]) tbg(13.55, y, BELT, mat.cylOld, {valve: false});
          man(13.0, 1.7, 0);
          camPost(13.1, 4.0, .7, -.7);                                                    // CAM 1
          area(13.2, -2.6, 14.7, 7.5);
          top = 2.6; break;
        }
        case 'blast': {                              // sandblasting (§5.2): the cabinet, inlet conveyor from the west, bucket elevator, dust collector south (§7.10)
          rect(6.4, -1.9, 9.7, -.1, 2.4, mat.dkgreen); P(6.38, -1.1, .04, .9, .7, mat.dark, .3);
          P(9.3, .25, .6, 4.4, .6, mat.dkgreen); P(9.3, .25, .9, .5, .9, mat.dkgreen, 4.4);   // elevator and its head
          const dust = M('#7f8784', {metalness: .4});
          P(8.0, -3.1, 1.3, 2.4, 1.3, dust, 1.5);                                         // dust collector
          { const h = new THREE.Mesh(new THREE.ConeGeometry(.9, .8, 4).rotateY(Math.PI / 4).rotateX(Math.PI), dust), p = local(8.0, -3.1); h.position.set(p.x, 1.1, p.z); h.castShadow = true; g.add(h); }
          for (const dx of [-.58, .58]) for (const dy of [-.58, .58]) P(8.0 + dx, -3.1 + dy, .08, 1.5, .08, mat.dark);
          P(8.0, -2.15, .3, .3, .7, mat.steel, 2.6);                                      // duct from the cabinet
          P(6.1, -.35, .5, 1.4, .25, mat.white); P(6.1, -.21, .4, .3, .02, mat.screen, .95);   // control panel
          for (const x of [4.4, 5.3]) tbg(x, -1.1, BELT, mat.cylOld, {valve: false});
          man(5.0, -.4, -Math.PI / 2);
          top = 2.7; break;
        }
        case 'pas': {                                // PERTA PAS: table scale on a green table inside a red frame, CAM 2 (§5.14)
          P(sx, sy, 1.0, .75, .7, mat.rack); P(sx, sy, .5, .06, .5, mat.white, .75); P(sx + .35, sy - .22, .2, .14, .05, mat.screen, .78);
          tbg(sx - .05, sy, .81, mat.cylBare, {valve: false});
          for (const x of [sx - .65, sx + .65]) for (const y of [sy - .5, sy + .5]) P(x, y, .08, 2.1, .08, mat.red);
          for (const y of [sy - .5, sy + .5]) P(sx, y, 1.38, .08, .08, mat.red, 2.02);
          for (const x of [sx - .65, sx + .65]) P(x, sy, .08, .08, 1.08, mat.red, 2.02);
          P(sx, sy + .42, .3, .18, .18, mat.dark, 1.84);
          { const led = new THREE.Mesh(new THREE.SphereGeometry(.05, 8, 6), mat.camLed), p = local(sx + .12, sy + .32); led.position.set(p.x, 1.93, p.z); g.add(led); }
          man(sx + 1.0, sy, Math.PI);
          // the OCR chamber south of the scale (Samuel 2026-12-03), open to the south so the overview sees in: LED bars inside, the
          // tabung on a turntable turned one full turn in front of the camera on the north wall, which unrolls it and reads NRP
          // and production date
          rect(10.4, -2.95, 10.5, -1.65, 2.0, mat.chamber); rect(11.5, -2.95, 11.6, -1.65, 2.0, mat.chamber);
          rect(10.4, -1.75, 11.6, -1.65, 2.0, mat.chamber); rect(10.4, -2.95, 11.6, -1.65, .08, mat.chamber, 2.0);
          P(11.0, -2.3, .5, .6, .5, mat.dark); PC(11.0, -2.3, .34, .06, mat.steel, .6);           // turntable on its motor base
          tbg(11.0, -2.3, .66, mat.cylBare, {valve: false});
          for (const x of [10.53, 11.47]) for (const y of [-2.7, -1.95]) P(x, y, .02, 1.3, .05, mat.lampu, .45);   // LED bars
          P(11.0, -1.78, .16, .16, .12, mat.dark, 1.0); P(11.0, -1.88, .09, .09, .08, mat.steel, 1.035);   // camera and lens
          P(11.63, -2.3, .02, .26, .4, mat.screen, 1.25);                                  // the read on a screen outside
          board(g, TEX.ocr, 1.0, .27, local(11.0, -2.97).setY(2.25), 0, mat.white);
          top = 2.6; break;
        }
        case 'las': {                                // a weld bench inside (the Ruang Las is outside the workshop): the BALANCER box, welder and gas bottle (§7.14)
          P(sx, sy, 1.2, .76, .7, mat.steel); tbg(sx - .2, sy, .76, mat.cylBare, {valve: false});
          P(sx + .85, sy - .15, .35, .55, .45, mat.blue2); PC(sx + .9, sy + .3, .1, 1.25, mat.drum);   // welder, gas bottle
          P(sx + .5, sy - .1, .4, .02, .03, mat.dark, .02);
          P(sx + 1.6, sy, 1.0, 1.0, .7, mat.red); board(g, TEX.balancer, .8, .22, local(sx + 1.6, sy + .37).setY(.75), Math.PI);
          man(sx, sy + .65, -Math.PI / 2); man(sx + 1.6, sy + .65, -Math.PI / 2);
          top = 1.8; break;
        }
        case 'stamp': {                              // the stamping bench: a tabung on its stand, the punch on a column (§7.15)
          rect(10.4, 2.9, 12.9, 3.9, .78, mat.rack);
          tbg(11.0, 3.4, .78, mat.cylBare, {valve: false}); tbg(12.3, 3.4, .78, mat.cylBare, {valve: false});
          P(11.6, 3.7, .12, .9, .12, mat.dark, .78); P(11.6, 3.55, .1, .1, .35, mat.dark, 1.6); PC(11.6, 3.4, .04, .3, mat.steel, 1.3);   // punch
          board(g, TEX.stamp, .8, .22, local(11.6, 3.92).setY(1.25), 0, mat.white);
          man(11.6, 2.4, Math.PI / 2);
          area(10.3, 2.7, 13.0, 4.1);
          top = 1.9; break;
        }
        case 'cat': {                                // the paint booth, open to the north, water curtain at the back, exhaust duct out through the south wall (§5.3)
          // walls and roof see-through panels on a booth frame, so the painting shows from the south (the overview looks from there)
          rect(-.8, -5.9, -.7, -3.3, 2.5, mat.kaca); rect(1.65, -5.9, 1.75, -3.3, 2.5, mat.kaca);
          rect(-.8, -5.9, 1.75, -5.8, 2.5, mat.kaca); rect(-.7, -5.78, 1.65, -5.74, 2.1, mat.water, .25);
          rect(-.8, -5.9, 1.75, -3.3, .08, mat.kaca, 2.5);
          for (const x of [-.75, 1.7]) for (const y of [-5.85, -3.35]) P(x, y, .1, 2.58, .1, mat.booth);   // frame posts
          for (const y of [-5.85, -3.35]) P(.475, y, 2.55, .1, .1, mat.booth, 2.48);
          for (const x of [-.75, 1.7]) P(x, -4.6, .1, .1, 2.6, mat.booth, 2.48);
          board(g, TEX.booth, 1.1, .3, local(.475, -3.26).setY(2.25), Math.PI, mat.white);   // faces the open (north) side
          rect(-.5, -7.45, 1.6, -5.9, 1.3, mat.pit, .2);                                   // exhaust box to the south wall
          PC(.55, -7.1, .25, 2.6, mat.meter, 1.5);                                         // stack up past the wall
          // two painters inside, north of the hanger rail (LOOP's south leg at y -4.6), spraying toward the water curtain
          for (const x of [.1, 1.1]) {
            man(x, -3.75, -Math.PI / 2); P(x, -4.05, .05, .08, .3, mat.dark, 1.75);       // spray gun at the hung tabung
            const k = new THREE.Mesh(new THREE.ConeGeometry(.2, .4, 14).rotateX(-Math.PI / 2), mat.kabut), p = local(x, -4.35); k.position.set(p.x, 1.8, p.z); g.add(k);   // its mist
          }
          PC(-.3, -2.8, .16, .35, mat.blue2); PC(-.3, -2.8, .17, .03, mat.white, .35);    // paint pot
          PC(1.5, -3.0, .05, .9, mat.dark); P(1.5, -3.0, .4, .25, .25, mat.blue2, .1);    // compressor hose reel
          area(-2.0, -7.4, 3.2, -2.6);
          top = 2.7; break;
        }
      }
      g.traverse(o => { o.userData.st = k; });
      this.group.add(g); this.pick.push(g);
      return {g, top: top + .3};
    }
    get done() { return this.base; }
    get afkir() { return this.hydroAfkir + this.lanes.AFKIR; }        // hydro rejects + the PAS afkir lane
    get passRate() { return 100 * this.done / (this.done + this.afkir); }
    processed(k) { return k === K.pas ? Object.values(this.lanes).reduce((a, b) => a + b) : this.seedCount[k]; }
  }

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
  const SITE_OFF = V(-12, 30, 34), INTRO_OFF = V(-40, 95, 110), CENTER = V(-3, 0, 1);   // centre biased left: in Desk the side panel is on the left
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
    label('⇣', '#dbe7fb', 'Dok masuk', B(1.9, HY + 1.2, 1.8), `Konveyor dok masuk: tabung dari truk SPBE ke ${ST[K.bongkar].n} (stasiun ${K.bongkar})`);
    label('⇡', '#dbe7fb', 'Dok keluar', B(-4.1, HY + 1.2, 1.8), `Konveyor dok keluar: tabung lolos dimuat ke truk SPBE (stasiun ${K.bongkar})`);
    label('⤴', '#1a9e4b', 'EXIT', B(-1.0, HY, 2.9), 'Pintu keluar (EXIT), satu-satunya di bengkel');
    label('▦', '#e3e9f2', 'Tabung Kusam', B(-2.0, 4.3, 1.8), `Tabung Kusam: tabung dari truk menunggu ${ST[K.seleksi].n} (stasiun ${K.seleksi})`);
    label('▦', '#e3e9f2', 'Tabung Hasil Pengecatan', B(-6.5, .35, 1.8), `Tabung hasil pengecatan menunggu ${ST[K.pasang].n} (stasiun ${K.pasang})`);}
  const tmpV = V(0, 0, 0), placed = [], PIN = {};
  function placePins() {
    const w = host.clientWidth, h = host.clientHeight; placed.length = 0;
    for (const p of pins) {
      const wp = p.world();
      if (!wp) { p.el.style.display = 'none'; continue; }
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
    if (s?.type === 'station') flyTo(PIN[s.k] ?? STPOS[s.k], s.k === K.cat ? V(-5, 8, -10) : V(-7, 8, 9.5), 1.1);   // the paint booth opens to the north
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
    let o = hit.object; while (o && o.userData.st === undefined) o = o.parent;
    select(o ? {type: 'station', k: o.userData.st} : null);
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
    return [['Tabung hari ini', num(s.done + s.afkir), 'data contoh · tampilan statis'], ['Lolos', pct(s.passRate) + '%', 'rentang 4,950–5,050 kg'],
      ['Afkir', num(s.afkir), `${num(s.hydroAfkir)} uji tekan · ${num(s.lanes.AFKIR)} berat`], ['Operator', OPERATORS, 'Shift A · tanpa identitas']];
  }
  function sitePanel(s) {
    const D = data?.kpis, done = D ? D.processed : s.done + s.afkir, pass = D ? D.pass_rate : s.passRate, afk = D ? D.afkir : s.afkir;
    const afkirList = data ? (data.recent_afkir || []).map(r => `<div class="li" data-open="Retest Tabung|${esc(r.name)}"><span class="dot" style="background:var(--red)"></span>${esc(r.tabung)}<span class="r mut">${esc(r.alasan_afkir)}</span></div>`).join('')
      : s.recentAfkir.slice(0, 4).map(c => `<div class="li" data-cyl="${c.id}"><span class="dot" style="background:var(--red)"></span>${c.id}<span class="r mut">${c.reason}</span></div>`).join('');
    return `<div class="ph"><div class="ic">BPT</div><div><div class="ey">Bengkel Pemeliharaan Tabung · BPT-${esc(s.code)}</div><h3>${esc(s.name)}</h3><div class="mut">${esc(s.area)}</div></div></div>
    <div class="chips"><span class="chip ok">Operasional</span><span class="chip">${ST.filter(x => !x.gone && x.auto).length} auto · ${ST.filter(x => !x.gone && !x.auto).length} manual</span><span class="chip rec">${ST.filter(x => x.cam).length} kamera audit</span><span class="chip">Bengkel 29,55 × 15,20 m</span>${data ? `<span class="chip">Data PERTA PAS · ${esc(data.date_label)}</span>` : ''}</div>
    <div class="grid">
      <div class="st"><small>Diproses hari ini</small><b>${num(done)}</b><div class="pb"><i style="width:${Math.min(100, 100 * done / DAY_TARGET)}%"></i></div><small>target ${num(DAY_TARGET)}</small></div>
      <div class="st"><small>Stasiun berhenti</small><b>${ST.filter(x => !x.gone && x.down).length}</b><small>dari ${ST.filter(x => !x.gone).length}</small></div>
      <div class="st"><small>Lolos</small><b>${pct(pass)}%</b></div>
      <div class="st"><small>Afkir</small><b>${num(afk)}</b></div>
    </div>
    <h4>Afkir terbaru</h4>${afkirList || '<div class="mut">Belum ada</div>'}`;
  }
  function stationPanel(k) {
    const s = bpt, st = ST[k];
    const rows = (PARAMS[st.key] || []).map(([a, b]) => `<div class="row"><span>${a}</span><span>${b}</span></div>`).join('');
    const D = data?.kpis;
    const lanes = k === K.pas ? `<h4>Jalur sortir PAS hari ini</h4><div class="chips">${Object.entries(D ? D.lanes : s.lanes).map(([n, v]) => `<span class="chip ${n === 'AFKIR' ? 'bad' : n === 'OK' ? 'ok' : ''}">${n} · ${num(v)}</span>`).join('')}</div>`
      : k === K.hydro ? `<h4>Gagal uji hari ini</h4><div class="chips"><span class="chip bad">AFKIR · ${num(D ? D.afkir_pengembangan : s.hydroAfkir)}</span></div>` : '';
    return `<div class="ph"><div class="ic" style="background:${st.auto ? COL.auto : COL.manual};color:#0f1b33">${k}</div><div><div class="ey">Stasiun ${k} · ${st.auto ? 'Otomatis' : 'Manual'}</div><h3>${esc(st.n)}</h3><div class="mut">${st.src}</div></div><button class="x" data-close>×</button></div>
    <div class="chips"><span class="chip ${st.auto ? 'auto' : 'man'}">${st.auto ? 'Auto' : 'Manual'}</span>${st.down ? `<span class="chip bad">${st.down.txt}</span>` : '<span class="chip ok">Beroperasi</span>'}${st.cam ? `<span class="chip rec">${st.cam} merekam</span>` : ''}${st.ops ? `<span class="chip">${st.ops} operator · Shift A</span>` : ''}</div>
    <div class="grid">
      <div class="st"><small>Diproses hari ini</small><b>${num(data ? data.per_station?.[st.no] || 0 : s.processed(k))}</b></div>
      <div class="st"><small>Operator</small><b>${st.ops}</b></div>
    </div>${rows}${lanes}${st.ws ? `<div class="li" data-open="Workstation|${esc(st.ws)}">Buka workstation di PERTA PAS →</div>` : ''}
    ${k === K.pas && data ? `<h4>Retest terakhir · PERTA PAS</h4>${(data.recent || []).map(r => `<div class="li" data-open="Retest Tabung|${esc(r.name)}"><span class="mut">${esc(String(r.waktu_baca).slice(11, 19))}</span> ${esc(r.tabung)}<span class="r mut">${r.berat_aktual ? kg(r.berat_aktual * 1000) + ' kg → ' : ''}${esc(r.jalur_pas || r.alasan_afkir)}</span></div>`).join('') || '<div class="mut">Belum ada</div>'}` : ''}`;
  }
  function table() {
    return `<table><thead><tr><th>#</th><th>Stasiun</th><th>Mode</th><th>Operator</th><th>Status</th></tr></thead><tbody>${ST.map((st, k) => { if (st.gone) return '';
      return `<tr data-st="${k}"><td>${k}</td><td>${esc(st.n)}</td><td><span class="chip ${st.auto ? 'auto' : 'man'}">${st.auto ? 'Auto' : 'Manual'}</span></td><td>${st.ops}</td><td>${st.down ? `<span class="chip bad">${st.down.txt}</span>` : '<span class="chip ok">Beroperasi</span>'}</td></tr>`; }).join('')}</tbody></table>`;
  }
  function refreshUI(force) {
    if (force) lastHTML = {};
    $('clock').textContent = clock();
    setHTML($('kpis'), kpis().map(([a, b, c]) => `<div class="kpi card"><small>${a}</small><b>${b}</b><div class="s">${c}</div></div>`).join(''));
    const s = bpt;
    setHTML($('panel'), sel?.type === 'station' ? stationPanel(sel.k) : sitePanel(s));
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
  }
  let press = null;
  on(root, 'pointerdown', e => { const el = e.button === 0 && e.target.closest(TAP); press = el ? {d: tapData(el), x: e.clientX, y: e.clientY} : null; });
  on(root, 'pointerup', e => { const p = press; press = null; if (p && Math.hypot(e.clientX - p.x, e.clientY - p.y) < 6) tapAct(p.d); });
  on(root, 'pointercancel', () => { press = null; });
  on(root, 'click', e => { const el = e.detail === 0 && e.target.closest(TAP); if (el) tapAct(tapData(el)); });   // keyboard Enter/Space on a button
  $('zin').onclick = () => camera.position.lerp(controls.target, .25);
  $('zout').onclick = () => camera.position.sub(controls.target).multiplyScalar(1.3).add(controls.target);
  const ikhtisar = () => !matchMedia('(max-width:760px)').matches ? [CENTER, SITE_OFF] : [V(0, 0, 0), SITE_OFF.clone().multiplyScalar(1.9)];
  on($('panel'), 'click', e => { if (e.target.closest('.ph') && !$('panel').querySelector('[data-close]')) $('panel').classList.toggle('lipat'); });
  $('home').onclick = () => { pins.forEach(q => q.el.classList.remove('open')); select(null); flyTo(...ikhtisar(), 1.2); };
  $('plan').onclick = () => { flyTo(V(0, 0, 0), V(0, 66, .01), 1.4); };
  const qEl = $('q');
  qEl.addEventListener('keydown', e => {
    if (e.key !== 'Enter') return;
    const q = e.target.value.trim().toLowerCase(); if (!q) return;
    const sn = q.match(/^(?:stasiun\s*)?(\d{1,2})$/);                 // '5' or 'stasiun 5' means a station
    if (sn && ST[+sn[1]] && !ST[+sn[1]].gone) return select({type: 'station', k: +sn[1]});
    const ks = ST.flatMap((s, k) => !s.gone && s.n.toLowerCase().includes(q) ? [k] : []);
    if (ks.length) { if (ks.length > 1) toast('Juga cocok: ' + ks.slice(1).map(k => k + ' · ' + ST[k].n).join(', ')); return select({type: 'station', k: ks[0]}); }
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
  sun.position.set(-20, 40, 18);                         // light, pins and panels are ready on the first frame; the intro flight starts at once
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
