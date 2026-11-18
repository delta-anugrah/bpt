"""Port PT Ciayumajakuning Gas's own twin (tools/bpt_live_cym.html: its building from Jesse's drawing of BPT Ciayu, 22
stations, Jesse 2026-11-03) into the bpt app as twin_cym.js (bpt_live.bundle.js TWIN_SENDIRI). A copy of port_twin.py: the
source began as the default standalone, so the same substitutions apply, except the site chip and the plant-name placeholder. Every replacement must
match exactly once."""
import os
import re
import sys

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bpt_live_cym.html')
OUT = os.path.expanduser('~/Desktop/bpt/bpt/public/js/bpt_live/twin_cym.js')
h = open(SRC).read()
css = re.search(r'<style>\n(.*?)</style>', h, re.S).group(1)
body = re.search(r'<body>\n(.*?)<script type="importmap">', h, re.S).group(1)
js = re.search(r'<script type="module">\n(.*?)</script>', h, re.S).group(1)


def sub(text, old, new, label):
	n = text.count(old)
	if n != 1:
		print(f'FAIL [{label}] ({n} matches): {old[:110]!r}')
		sys.exit(1)
	return text.replace(old, new)


# ---------- CSS: everything scoped to the shadow root ----------
css = sub(css, 'html,body{margin:0;height:100%;overflow:hidden;background:var(--bg);font:13px/1.35 Inter,system-ui,sans-serif;color:var(--ink)}',
          ':host{display:block;overflow:hidden;background:var(--bg);font:13px/1.35 var(--font-stack, Inter, system-ui, sans-serif);color:var(--ink)}', 'css body')
css = css.replace(':root{', ':host{').replace('position:fixed', 'position:absolute')
css = sub(css, 'max-height:calc(100vh - var(--tb) - 160px)', 'max-height:calc(100% - var(--tb) - 160px)', 'panel height')   # --tb keeps vh (viewport)
css += '.back{border:0;background:#f3f6fb;border-radius:10px;width:36px;height:36px;font-size:18px;line-height:1;cursor:pointer;color:var(--ink)}\n'
css += '.back:hover{background:#e8eef9}\n.sim{color:var(--muted);font-weight:500}\n'
# Desk only: Asisten BPT's chat sits bottom-right, so above phone width the twin mirrors its layout (panel, tools and
# table on the left, KPIs on the right). The standalone demo and its films keep the original layout.
# The KPIs start right of the tools (which end at 400px): fewer on narrow screens, and what still doesn't fit wraps
# under the row instead of sliding under the tools and the panel.
css += '@media (min-width:761px){.panel{right:auto;left:16px}.tools{right:auto;left:356px}.tbl{right:auto;left:16px}.kpis{left:416px;right:16px;flex-wrap:wrap;justify-content:flex-end}}\n'
css += '@media (min-width:761px) and (max-width:1000px){.kpi:nth-child(n+3){display:none}}@media (min-width:1101px) and (max-width:1199px){.kpi:nth-child(n+4){display:none}}'
# Desk: the header bar without the red-to-blue rule and the search box (Jesse 2026-10-22). The search keeps its room
# (visibility, not display) so the BPT's name and the Live pill stay on the right
css += '.top::after{display:none}.top .search{visibility:hidden}\n'
# five cards (Functional Test 2nd) wrap to two rows below about 1340px on the default (19-station) twin (its Afkir line is long):
# Operator, the 5th, goes first. Measured in Desk 2026-10-22 at 1161-1440 px
css += '@media (min-width:1200px) and (max-width:1379px){.kpi:nth-child(n+5){display:none}}\n'
# Desk only, phones: the site sheet starts folded to its heading (tap to open), so it doesn't cover the plant
css += '@media (max-width:760px){.panel.lipat:not(:has([data-close]))>:not(.ph){display:none}.panel:not(:has([data-close])) .ph{cursor:pointer}.panel:not(:has([data-close])) .ph::after{content:"▾";margin-left:auto;align-self:center;font-size:18px;color:var(--muted)}.panel.lipat:not(:has([data-close])) .ph::after{content:"▴"}}\n'
# Panduan 2025's long station names: the name column wraps, so Mode, Antrian and Status stay inside the 420px table
css += '.tbl td:nth-child(2){white-space:normal}\n'
assert 'position:fixed' not in css and ':root' not in css

# ---------- markup ----------
body = sub(body, '  <img src="pas-logo.png" alt="PERTA PAS">', '  <button class="back" id="back" title="Kembali" aria-label="Kembali">←</button>\n  <img id="logo" alt="PERTA PAS">', 'logo')
body = sub(body, '<span class="contoh" title=', '<span class="contoh" id="contoh" title=', 'contoh')
body = sub(body, '<aside class="panel card" id="panel">', '<aside class="panel card lipat" id="panel">', 'panel folded')

# ---------- JS ----------
J = js
J = sub(J, "import * as THREE from 'three';\nimport { OrbitControls } from 'three/addons/controls/OrbitControls.js';\n", '', 'imports')
J = sub(J, 'const DAY_TARGET = 2000;', 'let DAY_TARGET = 2000;', 'target')
# Desk names the BPT from its records (applyData); the source's own name is on Pertamina's registered list, which never
# goes into a bundle (/assets is public, audit 2026-10-26)
J = sub(J, "name: 'PT Ciayumajakuning Gas', area: 'Kab. Cirebon, Jawa Barat'", "name: 'BPT', area: 'Indonesia'", 'plant name')
J = sub(J, 'const OPERATORS = ST.reduce(', 'let OPERATORS = ST.reduce(', 'operators')
J = sub(J, 'let seed = 20261013;', 'let seed = opts.seed ?? 20261013;', 'seed')        # per BPT, so two twins don't move alike
# the camera centre is biased so the plant clears the side panel; in Desk the panel is on the left (see the CSS above)
J = sub(J, 'CENTER = V(4.5, 0, -2);   // centre biased right so the annex clears the side panel',
        'CENTER = V(-3, 0, -8);   // centre biased left: in Desk the side panel is on the left', 'camera centre')
# phones (the layout below 761px): the overview frames the whole plant, pulled back for the tall screen, without the
# desktop's left bias; the folded site sheet opens and closes on its heading
J = sub(J, "$('home').onclick = () =>", """const ikhtisar = () => !matchMedia('(max-width:760px)').matches ? [CENTER, SITE_OFF] : [V(3.4, 0, -8.2), SITE_OFF.clone().multiplyScalar(2.2)];
on($('panel'), 'click', e => { if (e.target.closest('.ph') && !$('panel').querySelector('[data-close]')) $('panel').classList.toggle('lipat'); });
$('home').onclick = () =>""", 'phone overview')
assert J.count('flyTo(CENTER, SITE_OFF, ') == 2
J = J.replace('flyTo(CENTER, SITE_OFF, ', 'flyTo(...ikhtisar(), ')
# data mode: the AutoERP snapshot (plant, stations, daily totals) is applied before the plant is built, so names and colours start right
J = sub(J, 'const hasil = (c, k) => HASIL[ST[k].key](c, plates(c.w0));\n', """// ---------- AutoERP data (BPT app): the real plant, stations and daily totals; the moving cylinders stay a simulation ----------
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
""", 'data')
J = sub(J, "const canvas = document.getElementById('c');", "const canvas = byId('c');", 'canvas')
J = sub(J, """catch (e) { document.body.insertAdjacentHTML('beforeend', '<div class="fail">Tampilan 3D butuh WebGL. Buka di Chrome, Edge atau Safari versi terbaru.</div>'); throw e; }""",
        """catch (e) { root.innerHTML = `<style>${CSS}</style><div class="fail">Tampilan 3D butuh WebGL. Buka di Chrome, Edge atau Safari versi terbaru.</div>`; return {update() {}, pause() {}, resume() {}, dispose() {}}; }""", 'webgl')
J = sub(J, "new THREE.TextureLoader().load(src)", "new THREE.TextureLoader().load(ASSET + src)", 'textures')
# the BPT name board (board_bpt.png) is painted for PT Sumedang Indah; in Desk every BPT gets its own name and area on it
J = sub(J, "const TEX = {bpt: tex('board_bpt.png'),", """const TEX = {bpt: data ? papan() : tex('board_bpt.png'),""", 'board tex')
# so is the trucks' side board (truck_board_pso.png, Gambar 4.3 p.30: "PT. SUMEDANG INDAH … Kab. Sumedang")
J = sub(J, "pso: tex('truck_board_pso.png'),", "pso: data ? papanTruk() : tex('truck_board_pso.png'),", 'truck board tex')
J = sub(J, "const tex = src =>", """function papan() {                                   // the board's logos with this BPT's lines in the middle panel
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
const tex = src =>""", 'board canvas')
# a stopped station (Workstation status in AutoERP) holds its cylinder; the line backs up behind it
J = sub(J, "        if (c.wait > 0) { c.wait -= dt * this.speed; if (c.wait <= 0 && c.after) { const f = c.after; c.after = null; f(); } continue; }",
        """        if (c.wait > 0) {
          const sk = P.stops[c.si - 1]?.k;
          if (typeof sk === 'number' && ST[sk].down) continue;           // stopped station (AutoERP status): it keeps the cylinder
          c.wait -= dt * this.speed; if (c.wait <= 0 && c.after) { const f = c.after; c.after = null; f(); } continue;
        }""", 'hold')
# the stations off the conveyors stop too: unloading takes no cylinder, the valve bench and the las tables pause
J = sub(J, "if (tin.st === 'dock' && tin.n > 0 && this.intakeT <= 0", "if (tin.st === 'dock' && tin.n > 0 && !ST[K.bongkar].down && this.intakeT <= 0", 'bongkar down')
J = sub(J, "    const b = this.bench;\n", "    const b = this.bench;\n    if (ST[K.vtest].down) return;\n", 'vtest down')
J = sub(J, "    const gd = this.gd;\n", "    const gd = this.gd;\n    if (ST[K.las].down) return;                                         // las stopped (AutoERP status)\n", 'gudang down')
J = sub(J, "const bpt = new Site(PLANT);", "bpt = new Site(PLANT);", 'site')
J = sub(J, "const pinsEl = document.getElementById('pins');", "const pinsEl = byId('pins');", 'pins el')
J = sub(J, "    const c = st.auto ? COL.auto : COL.manual;\n", "    const c = st.down ? st.down.col : st.auto ? COL.auto : COL.manual;\n", 'pin colour')
J = sub(J, '<span class="t">${st.n}</span>`', '<span class="t">${esc(st.n)}${st.down ? \' · \' + st.down.txt : \'\'}</span>`', 'pin label')
J = sub(J, "  const w = innerWidth, h = innerHeight; placed.length = 0;", "  const w = host.clientWidth, h = host.clientHeight; placed.length = 0;", 'pins size')
J = sub(J, "canvas.addEventListener('pointerdown', e =>", "on(canvas, 'pointerdown', e =>", 'canvas down')
J = sub(J, "canvas.addEventListener('pointerup', e => {", "on(canvas, 'pointerup', e => {", 'canvas up')
J = sub(J, "const $ = id => document.getElementById(id);", "const $ = byId;                                         // lookups inside this twin's shadow root", 'dollar')
J = sub(J, "toast.h = setTimeout(", "toast.h = timers.toast = setTimeout(", 'toast timer')
# KPIs / panels / table read the AutoERP numbers when there are any
J = sub(J, """function kpis() {
  const s = bpt;
  return [""", """function kpis() {
  const s = bpt, D = data?.kpis;
  if (D) return [['Tabung hari ini', num(D.processed), `data ${esc(data.date_label)}`],
    ['Functional Test', num(D.functional_test), `uji tekan · ${num(D.afkir_pengembangan)} afkir`], ['Lolos', pct(D.pass_rate) + '%', 'rentang 4,950–5,050 kg'],
    ['Afkir', num(D.afkir), `${num(D.afkir_bocor)} bocor · ${num(D.afkir_pengembangan)} uji tekan · ${num(D.afkir_tebal)} tebal · ${num(D.afkir_berat)} berat`],
    ['Operator', num(D.operators), 'Shift A · tanpa identitas']];
  return [""", 'kpis')
J = sub(J, """function sitePanel(s) {
  const busiest""", """function sitePanel(s) {
  const D = data?.kpis, done = D ? D.processed : s.done + s.afkir, pass = D ? D.pass_rate : s.passRate, afk = D ? D.afkir : s.afkir;
  const afkirList = data ? (data.recent_afkir || []).map(r => `<div class="li" data-open="Retest Tabung|${esc(r.name)}"><span class="dot" style="background:var(--red)"></span>${esc(r.tabung)}<span class="r mut">${esc(r.alasan_afkir)}</span></div>`).join('')
    : s.recentAfkir.slice(0, 4).map(c => `<div class="li" data-cyl="${c.id}"><span class="dot" style="background:var(--red)"></span>${c.id}<span class="r mut">${c.reason}</span></div>`).join('');
  const busiest""", 'site panel head')
J = sub(J, '<div class="ey">Bengkel Pemeliharaan Tabung · BPT-${s.code}</div><h3>${s.name}</h3><div class="mut">${s.area}</div></div></div>',
        '<div class="ey">Bengkel Pemeliharaan Tabung · BPT-${esc(s.code)}</div><h3>${esc(s.name)}</h3><div class="mut">${esc(s.area)}</div></div></div>', 'site panel names')
J = sub(J, '<span class="chip">Produksi · Annealing · Kantor</span></div>',
        '<span class="chip">Produksi · Annealing · Kantor</span>${data ? `<span class="chip">Data PERTA PAS · ${esc(data.date_label)}</span>` : \'\'}</div>', 'site chips')
J = sub(J, """    <div class="st"><small>Diproses hari ini</small><b>${num(s.done + s.afkir)}</b><div class="pb"><i style="width:${Math.min(100, 100 * (s.done + s.afkir) / DAY_TARGET)}%"></i></div><small>target ${num(DAY_TARGET)}</small></div>""",
        """    <div class="st"><small>Diproses hari ini</small><b>${num(done)}</b><div class="pb"><i style="width:${Math.min(100, 100 * done / DAY_TARGET)}%"></i></div><small>target ${num(DAY_TARGET)}</small></div>""", 'site processed')
J = sub(J, """    <div class="st"><small>Lolos</small><b>${pct(s.passRate)}%</b></div>
    <div class="st"><small>Afkir</small><b>${num(s.afkir)}</b></div>""", """    <div class="st"><small>Lolos</small><b>${pct(pass)}%</b></div>
    <div class="st"><small>Afkir</small><b>${num(afk)}</b></div>""", 'site pass')
J = sub(J, '${b.k} · ${ST[b.k].n}<span class="r mut">', '${b.k} · ${esc(ST[b.k].n)}<span class="r mut">', 'busiest names')
J = sub(J, """  <h4>Afkir terbaru</h4>${s.recentAfkir.slice(0, 4).map(c => `<div class="li" data-cyl="${c.id}"><span class="dot" style="background:var(--red)"></span>${c.id}<span class="r mut">${c.reason}</span></div>`).join('') || '<div class="mut">Belum ada</div>'}`;""",
        """  <h4>Afkir terbaru</h4>${afkirList || '<div class="mut">Belum ada</div>'}`;""", 'site afkir')
J = sub(J, """  const lanes = k === K.pas ? `<h4>Jalur sortir PAS hari ini</h4><div class="chips">${Object.entries(s.lanes).map(""",
        """  const D = data?.kpis;
  const lanes = k === K.pas ? `<h4>Jalur sortir PAS hari ini</h4><div class="chips">${Object.entries(D ? D.lanes : s.lanes).map(""", 'lanes data')
J = sub(J, "<span class=\"chip bad\">AFKIR · ${num(s.hydroAfkir)}</span>", "<span class=\"chip bad\">AFKIR · ${num(D ? D.afkir_pengembangan : s.hydroAfkir)}</span>", 'hydro data')
J = sub(J, '<div class="ey">Stasiun ${k} · ${st.auto ? \'Otomatis\' : \'Manual\'}</div><h3>${st.n}</h3>',
        '<div class="ey">Stasiun ${k} · ${st.auto ? \'Otomatis\' : \'Manual\'}</div><h3>${esc(st.n)}</h3>', 'station name')
J = sub(J, """<span class="chip ${ss.held ? 'warn' : ss.busy ? 'ok' : ''}">${ss.held ? 'Tertahan' : ss.busy ? 'Memproses' : 'Siap'}</span>${st.cam""",
        """${st.down ? `<span class="chip bad">${st.down.txt}</span>` : `<span class="chip ${ss.held ? 'warn' : ss.busy ? 'ok' : ''}">${ss.held ? 'Tertahan' : ss.busy ? 'Memproses' : 'Siap'}</span>`}${st.cam""", 'station chips')
J = sub(J, "    <div class=\"st\"><small>Diproses hari ini</small><b>${num(s.processed(k))}</b></div>",
        "    <div class=\"st\"><small>Diproses hari ini</small><b>${num(data ? data.per_station?.[st.no] || 0 : s.processed(k))}</b></div>", 'station processed')
J = sub(J, """  </div>${rows}${lanes}
  <h4>Catatan terakhir</h4>""", """  </div>${rows}${lanes}${st.ws ? `<div class="li" data-open="Workstation|${esc(st.ws)}">Buka workstation di PERTA PAS →</div>` : ''}
  ${k === K.pas && data ? `<h4>Retest terakhir · PERTA PAS</h4>${(data.recent || []).map(r => `<div class="li" data-open="Retest Tabung|${esc(r.name)}"><span class="mut">${esc(String(r.waktu_baca).slice(11, 19))}</span> ${esc(r.tabung)}<span class="r mut">${r.berat_aktual ? kg(r.berat_aktual * 1000) + ' kg → ' : ''}${esc(r.jalur_pas || r.alasan_afkir)}</span></div>`).join('') || '<div class="mut">Belum ada</div>'}` : ''}
  <h4>${data ? 'Alur simulasi <span class="sim">· bukan data</span>' : 'Catatan terakhir'}</h4>""", 'station data lists')
J = sub(J, "  return ST[atSt(c)].n;", "  return esc(ST[atSt(c)].n);", 'where esc')
J = sub(J, "  <div class=\"chips\">${cylStatus(c)}", "  <div class=\"chips\">${data ? '<span class=\"chip warn\">Simulasi</span>' : ''}${cylStatus(c)}", 'cyl sim chip')
J = sub(J, "return `<tr data-st=\"${k}\"><td>${k}</td><td>${st.n}</td>", "return `<tr data-st=\"${k}\"><td>${k}</td><td>${esc(st.n)}</td>", 'table name')
J = sub(J, "<td>${ss.held ? '<span class=\"chip warn\">Tertahan</span>' : ss.busy",
        "<td>${st.down ? `<span class=\"chip bad\">${st.down.txt}</span>` : ss.held ? '<span class=\"chip warn\">Tertahan</span>' : ss.busy", 'table status')
# taps: inside the shadow root; data-open links open the AutoERP form
J = sub(J, "const TAP = '[data-st],[data-cyl],[data-truck],[data-close],[data-tab]';", "const TAP = '[data-st],[data-cyl],[data-truck],[data-close],[data-tab],[data-open]';", 'tap sel')
J = sub(J, "  if (d.tab) { tab = d.tab; document.querySelectorAll('.tabs button')", "  if (d.open) { const [dt, name] = d.open.split('|'); return opts.onOpen?.(dt, name); }\n  if (d.tab) { tab = d.tab; root.querySelectorAll('.tabs button')", 'tab act')
J = sub(J, "document.addEventListener('pointerdown', e => { const el", "on(root, 'pointerdown', e => { const el", 'doc down')
J = sub(J, "document.addEventListener('pointerup', e => { const p = press;", "on(root, 'pointerup', e => { const p = press;", 'doc up')
J = sub(J, "document.addEventListener('pointercancel', () => { press = null; });", "on(root, 'pointercancel', () => { press = null; });", 'doc cancel')
J = sub(J, "document.addEventListener('click', e => { const el = e.detail === 0", "on(root, 'click', e => { const el = e.detail === 0", 'doc click')
J = sub(J, "  toast('Tidak ditemukan di ' + bpt.name);\n});", "  if (opts.onSearch) opts.onSearch(e.target.value.trim()); else toast('Tidak ditemukan di ' + bpt.name);   // records: the page opens the form\n});", 'search')
J = sub(J, """function resize() { renderer.setSize(innerWidth, innerHeight, false); camera.aspect = innerWidth / innerHeight; camera.updateProjectionMatrix(); }
addEventListener('resize', resize); resize();
// header facts come from the data, not from hard-coded markup
const nST = ST.filter(st => !st.gone).length;
$('siteId').innerHTML = `<span class="tag">${PLANT.code}</span><span><b>${PLANT.name}</b><small>${nST} stasiun · 1 lini</small></span>`;
$('tabSt').textContent = `Stasiun ${nST}`;""", """function resize() {                                  // sized by the host element; a hidden page reports 0x0 and is skipped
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
if (opts.onBack) $('back').onclick = () => opts.onBack(); else $('back').remove();""", 'resize + header')
# Desk: zooming out past the limit (3 wheel notches within 0.6 s) opens the Pertamina map
J = sub(J, "renderer.setAnimationLoop(() => {\n  try {", """// a wheel over a station pin still zooms (and scrolls out to the map): pins sit over the canvas and take pointer events
on(byId('pins'), 'wheel', e => canvas.dispatchEvent(new WheelEvent('wheel', e)), {passive: true});
let hits = [];
if (opts.onPeta) on(canvas, 'wheel', e => {
  if (e.deltaY <= 0 || fly || camera.position.distanceTo(controls.target) < controls.maxDistance - 3) { hits = []; return; }
  const t = performance.now(); hits = hits.filter(x => t - x < 600).concat(t);
  if (hits.length >= 3) { hits = []; opts.onPeta(); }
}, {passive: true});
const loop = () => {\n  try {""", 'loop head + scroll out')
J = sub(J, """  } catch (err) { if (!failed) { failed = true; console.error('BPT Live loop:', err); } }   // keep the loop alive; report once
});""", """  } catch (err) { if (!failed) { failed = true; console.error('BPT Live loop:', err); } }   // keep the loop alive; report once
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
};""", 'loop tail')
assert 'document.addEventListener' not in J and 'innerWidth' not in J and "document.getElementById" not in J, 'leftover globals'

from spanduk import spanduk  # noqa: E402
J = spanduk(J, 'board(g, TEX.bpt, 4, 1.2, B(-5.95, -25.37, 3.4), 0, mat.green);', 0, 24.83, 17)   # Sumedang's name banner on every twin (Abel 2026-11-18)

tl = lambda t: t.replace('\\', '\\\\').replace('`', '\\`').replace('${', '\\${')   # safe inside a JS template literal
ind = lambda t: '\n'.join(('  ' + ln) if ln.strip() else ln for ln in t.split('\n'))
out = f"""// BPT Live: the 3D twin of a BPT (Bengkel Pemeliharaan Tabung) for the bpt app.
// Generated from the standalone demo (MotionClone/bpt-live/index.html) and kept as one mountable module:
// mount(host, {{assetBase, snapshot, seed, onBack, onOpen, onSearch, onPeta}}) -> {{update, perintah, pause, resume, dispose}}.
// It renders into a shadow root (no global CSS, no global listeners) and is sized by its host element.
// With an AutoERP snapshot the plant, stations, operators, station status and daily totals are real;
// the cylinders moving on the conveyors are always a simulation.
import * as THREE from 'three';
import {{OrbitControls}} from 'three/examples/jsm/controls/OrbitControls.js';

const CSS = `{tl(css)}`;
const HTML = `{tl(body)}`;

export function mount(host, opts = {{}}) {{
  const root = host.shadowRoot || host.attachShadow({{mode: 'open'}});
  root.innerHTML = `<style>${{CSS}}</style>${{HTML}}`;
  const ac = new AbortController(), on = (t, ev, fn, o) => t.addEventListener(ev, fn, {{...o, signal: ac.signal}});
  const byId = id => root.getElementById(id), ASSET = opts.assetBase || '', timers = {{}};

{ind(J)}
}}
"""
os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, 'w').write(out)
print('wrote', OUT, len(out.splitlines()), 'lines')
