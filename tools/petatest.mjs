// Test BPT Live's map + cloud switch (bpt.live.halaman) from the built bundle, outside Frappe, with stubbed xcall/realtime:
// Pertamina opens on Indonesia with a sea label per MOR and no pins (~600 BPTs would bury it); a MOR label flies into that
// MOR and shows only its pins (a card on hover); a pin dives into its BPT; with Pertamina's registered list every MOR 3 BPT
// is a pin, a map copy of Sumedang with its own numbers, and the header's search finds one by name and dives in; Peta brings back Indonesia; Kembali goes one level up (a twin to its MOR, a MOR to Indonesia, Indonesia to Desk); Asisten's camera commands enter (or switch to) the
// right BPT from any level, and its map moves (peta, mor) leave a twin or fly the map; route options switch sites; a Pertamina MOR user stays on its MOR; 1 BPT has no map; at most
// 2 WebGL canvases at once; the clouds always end open. Run `bench build --app bpt` first. Stills to out/peta_*.jpg.
import {chromium} from 'playwright-core';
import {existsSync, mkdirSync, readdirSync, statSync} from 'fs';

const APP = new URL('../bpt/public/', import.meta.url).pathname, OUT = new URL('out/', import.meta.url).pathname;
const BUNDLE = readdirSync(APP + 'dist/js').filter(f => /^bpt_live\.bundle\.[^.]+\.js$/.test(f)).map(f => APP + 'dist/js/' + f)
  .sort((a, b) => statSync(b).mtimeMs - statSync(a).mtimeMs)[0];
const serve = route => {   // petatest.html as index.html, the newest built bundle, the registered list, the app's images under /assets/bpt/
  const f = new URL(route.request().url()).pathname.slice(1);
  const p = f === 'index.html' ? new URL('petatest.html', import.meta.url).pathname : f === 'bpt_live.bundle.js' ? BUNDLE
    : f === 'terdaftar.json' ? new URL('../bpt/terdaftar.json', import.meta.url).pathname : APP + f.replace(/^assets\/bpt\//, '');
  return existsSync(p) ? route.fulfill({path: p}) : route.fulfill({status: 404});
};
const exe = process.env.BPT_CHROME || undefined;  // unset: the Chromium build of the pinned playwright-core
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: exe, headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu']});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); };
const SMD = 'PT Sumedang Indah', MBD = 'PT Mebidangro Gas', AMB = 'PT Ambon Manise Gas', BTC = 'PT Banten <b>Contoh</b>';

async function open(q) {
  const page = await browser.newPage({viewport: {width: 1440, height: 860}});
  const errs = []; page.on('pageerror', e => errs.push(e.message)); page.on('console', m => { if (m.type() === 'error' && !m.text().startsWith('Failed to load resource')) errs.push(m.text()); });
  page.on('response', r => { if (r.status() >= 400) errs.push(r.status() + ' ' + r.url()); });
  await page.route('http://peta.test/**', serve);
  await page.goto('http://peta.test/index.html' + q);
  page.errs = errs;
  return page;
}
// the view now: which host shows, the twin's header, the map's visible MOR and BPT cards, its header, the pills, the clouds
const state = page => page.evaluate(() => {
  const [tw, pt, ui] = document.querySelectorAll('.bpt-live-host'), shown = e => e && e.style.display !== 'none';
  const vis = sel => [...(pt.shadowRoot?.querySelectorAll(sel) || [])].filter(d => d.style.display !== 'none').map(d => d.querySelector('b.n').textContent);
  return {
    twin: shown(tw) && !!tw.shadowRoot?.getElementById('siteId'), site: tw.shadowRoot?.getElementById('siteId')?.innerText.replace(/\s+/g, ' ') || '',
    map: shown(pt) && !!pt.shadowRoot, mors: vis('.kartu.mor'),
    bpts: [...(pt.shadowRoot?.querySelectorAll('.pin') || [])].filter(d => d.style.display !== 'none').map(d => d.querySelector('.nama').textContent),
    pins: [...(pt.shadowRoot?.querySelectorAll('.pin') || [])].filter(d => d.style.display !== 'none').map(d => d.querySelector('b').textContent).sort(),
    judul: pt.shadowRoot?.querySelector('.net .id')?.textContent || '', routes: LOG.routes.length,
    peta: getComputedStyle(ui.shadowRoot.querySelector('.peta')).display !== 'none', clouds: ui.shadowRoot.querySelector('.awan').classList.contains('tutup'),
    kosong: ui.shadowRoot.querySelector('.kosong')?.textContent || '', panel: tw.shadowRoot?.getElementById('panel')?.innerText.replace(/\s+/g, ' ').slice(0, 120) || '',
  };
});
const settle = (page, fn, ms = 9000) => page.waitForFunction(fn, null, {timeout: ms}).catch(() => {});
const onTwin = (page, name) => settle(page, `(() => { const [tw,,ui] = document.querySelectorAll('.bpt-live-host'); return tw.style.display !== 'none' && (tw.shadowRoot?.getElementById('siteId')?.textContent || '').includes(${JSON.stringify(name)}) && !ui.shadowRoot.querySelector('.awan').classList.contains('tutup'); })()`);
const onMap = page => settle(page, `(() => { const [tw, pt, ui] = document.querySelectorAll('.bpt-live-host'); return pt.style.display !== 'none' && tw.style.display === 'none' && !ui.shadowRoot.querySelector('.awan').classList.contains('tutup'); })()`);
// a level has settled when it is on screen: Indonesia shows MOR cards, a MOR its BPT pins
const onLevel = (page, mor) => settle(page, `(() => { const pt = document.querySelectorAll('.bpt-live-host')[1].shadowRoot; const v = s => [...pt.querySelectorAll(s)].some(d => d.style.display !== 'none');
  return ${mor ? `pt.querySelector('.net .id').textContent === 'MOR ${mor}' && v('.pin') && !v('.kartu.mor')` : `v('.kartu.mor') && !v('.pin')`}; })()`);
const tap = (page, sel, text) => page.evaluate(([sel, text]) => [...document.querySelectorAll('.bpt-live-host')[1].shadowRoot.querySelectorAll(sel)]
  .find(d => (d.querySelector('b.n') || d.querySelector('.nama'))?.textContent === text).click(), [sel, text]);
const kembali = page => page.evaluate(() => document.querySelectorAll('.bpt-live-host')[2].shadowRoot.querySelector('.kembali').click());
const petaPill = page => page.evaluate(() => document.querySelectorAll('.bpt-live-host')[2].shadowRoot.querySelector('.peta').click());
// the twin's station pins: number -> label
const pinTwin = page => page.evaluate(() => Object.fromEntries([...document.querySelector('.bpt-live-host').shadowRoot.querySelectorAll('.pin')]
  .map(p => [p.querySelector('.n')?.textContent, p.querySelector('.t')?.textContent]).filter(([n]) => /^\d+$/.test(n))));
// a map copy's default (19-station) twin names its stations itself (§7, seal tape 16), never with its template's names
// (Jesse 2026-10-29)
const namaSendiri = p => p[9] === 'Sandblasting Tabung' && p[12] === 'Penimbangan Tabung' && p[16] === 'Seal Tape Valve' && p[17] === 'Pasangan Valve'
  && Object.keys(p).length === 19 && !Object.values(p).some(t => /Seal Tape Katup|Cek Berat|Sandblast$|Timbang Akhir/.test(t));

try {
  // Pertamina, 8 BPTs: Indonesia first, a card per MOR
  let page = await open('');
  await onMap(page); await onLevel(page, 0); await page.waitForTimeout(800);
  let s = await state(page);
  check(s.map && !s.twin && s.mors.join() === 'MOR 1,MOR 2,MOR 3,MOR 4,MOR 5,MOR 6,MOR 7,MOR 8' && !s.bpts.length && s.judul === 'ID' && !s.peta && !s.clouds,
    'Indonesia first: 8 MOR cards, no BPT cards, no pills: ' + JSON.stringify(s));
  check(!s.pins.length, 'Indonesia: no pins, only the MOR labels: ' + s.pins);
  // the clock: three zones, one of them on, its UTC offset in the badge
  const jam = await page.evaluate(() => { const j = document.querySelectorAll('.bpt-live-host')[1].shadowRoot.querySelector('.jam');
    return {utc: j.querySelector('.zh b')?.textContent, on: j.querySelector('.zona .on b')?.textContent, n: j.querySelectorAll('.zona span').length, angka: j.querySelector('.angka')?.textContent}; });
  check(jam.n === 3 && /^UTC \+[789]$/.test(jam.utc) && ['WIB', 'WITA', 'WIT'].includes(jam.on) && /^\d\d:\d\d$/.test(jam.angka), 'clock: ' + JSON.stringify(jam));
  await page.screenshot({path: OUT + 'peta_indonesia.jpg', type: 'jpeg', quality: 85});

  // MOR 1's card flies into MOR 1: its one BPT
  await tap(page, '.kartu.mor', 'MOR 1'); await onLevel(page, 1); await page.waitForTimeout(1800);   // the flight takes 1.6 s
  s = await state(page);
  check(s.bpts.join() === MBD && s.pins.join() === 'MBD' && !s.mors.length && s.judul === 'MOR 1', 'MOR 1 level: only its pin and card: ' + JSON.stringify(s));
  await page.screenshot({path: OUT + 'peta_mor1.jpg', type: 'jpeg', quality: 85});

  // its card dives into the twin
  await tap(page, '.pin', MBD); await onTwin(page, MBD);
  s = await state(page);
  check(s.twin && !s.map && s.site.includes(MBD) && s.peta, 'card → twin, Peta pill shown: ' + JSON.stringify(s));
  const nan = await page.evaluate(() => document.querySelector('.bpt-live-host').shadowRoot.textContent.match(/.{0,30}\b(NaN|undefined)\b.{0,30}/)?.[0]);
  check(!nan, 'the twin shows no NaN/undefined: ' + nan);
  await page.waitForTimeout(2500);
  await page.screenshot({path: OUT + 'peta_twin.jpg', type: 'jpeg', quality: 85});

  // Peta: clouds part over MOR 1, the camera pulls back to Indonesia
  await petaPill(page);
  await page.waitForTimeout(700);
  await page.screenshot({path: OUT + 'peta_awan.jpg', type: 'jpeg', quality: 85});
  await onMap(page); await onLevel(page, 0);
  s = await state(page);
  check(s.map && !s.twin && !s.peta && s.mors.length === 8 && !s.bpts.length, 'Peta → back to Indonesia: ' + JSON.stringify(s));

  // Kembali inside a MOR flies back out to Indonesia, and stays in BPT Live
  await tap(page, '.kartu.mor', 'MOR 3'); await onLevel(page, 3);
  check((await state(page)).bpts.join() === SMD, 'MOR 3 shows Sumedang');
  await kembali(page); await onLevel(page, 0);
  s = await state(page);
  check(s.mors.length === 8 && s.judul === 'ID' && !s.routes, 'Kembali in a MOR flies back out to Indonesia: ' + JSON.stringify(s));

  // Kembali on a twin goes back to its MOR, then to Indonesia, then to Desk
  await tap(page, '.kartu.mor', 'MOR 3'); await onLevel(page, 3); await page.waitForTimeout(1800);
  await tap(page, '.pin', SMD); await onTwin(page, SMD);
  await kembali(page); await onMap(page); await onLevel(page, 3);
  s = await state(page);
  check(s.bpts.join() === SMD && !s.routes, 'Kembali on a twin lands on its MOR: ' + JSON.stringify(s));
  await kembali(page); await onLevel(page, 0);
  s = await state(page);
  check(s.judul === 'ID' && s.mors.length === 8 && !s.routes, 'Kembali on the MOR goes to Indonesia: ' + JSON.stringify(s));
  await kembali(page); await page.waitForTimeout(100);
  check((await state(page)).routes === 1, 'Kembali on Indonesia goes to Desk');

  // Kembali pressed fast, three times on a twin (Abel 2026-12-01): each press is one level, queued behind the transition
  // under way (it was dropped, or restarted the flight home), so the third lands on Desk; a fourth is dropped there
  await tap(page, '.kartu.mor', 'MOR 3'); await onLevel(page, 3); await page.waitForTimeout(1800);
  await tap(page, '.pin', SMD); await onTwin(page, SMD);
  const rute0 = (await state(page)).routes;
  for (let i = 0; i < 4; i++) { await kembali(page); await page.waitForTimeout(120); }
  await onMap(page); await onLevel(page, 0);
  await page.waitForFunction(n => LOG.routes.length > n, rute0, {timeout: 10000}).catch(() => {});
  s = await state(page);
  check(s.routes === rute0 + 1 && s.judul === 'ID', 'four fast Kembali presses on a twin: MOR, Indonesia, then Desk once: ' + JSON.stringify(s));

  // inside MOR 5, its pin dives into its BPT; Peta comes back out
  await tap(page, '.kartu.mor', 'MOR 5'); await onLevel(page, 5); await page.waitForTimeout(1800);
  check((await state(page)).pins.join() === 'GKS', 'MOR 5 shows only its pin');
  await page.evaluate(() => [...document.querySelectorAll('.bpt-live-host')[1].shadowRoot.querySelectorAll('.pin')].find(p => p.querySelector('b').textContent === 'GKS').click());
  await onTwin(page, 'PT Gerbangkertosusila Gas');
  check((await state(page)).site.includes('PT Gerbangkertosusila Gas'), 'a pin inside its MOR enters its BPT');
  await petaPill(page); await onMap(page); await onLevel(page, 0);

  // Asisten from the Indonesia level: a move with bpt dives into that BPT (through its MOR), then selects the station
  await page.evaluate(n => bpt.live.twin.perintah({aksi: 'stasiun', stasiun: 5, bpt: n}), AMB);
  await onTwin(page, AMB); await page.waitForTimeout(1200);
  s = await state(page);
  check(s.site.includes(AMB) && /Cek Berat/.test(s.panel), 'perintah({bpt}) from Indonesia enters that BPT and selects station 5: ' + JSON.stringify(s));
  // cmd.bpt switches from one twin to another; without bpt on the map it enters the last BPT
  await page.evaluate(n => bpt.live.twin.perintah({aksi: 'stasiun', stasiun: 3, bpt: n}), SMD);
  await onTwin(page, SMD); await page.waitForTimeout(1200);
  s = await state(page);
  check(s.site.includes(SMD) && /Functional Test/.test(s.panel), 'cmd.bpt switches BPT and forwards the command: ' + JSON.stringify(s));
  await petaPill(page); await onMap(page);
  await page.evaluate(() => bpt.live.twin.perintah({aksi: 'stasiun', stasiun: 5}));
  await onTwin(page, SMD);
  check((await state(page)).site.includes(SMD), 'perintah on the map enters the last BPT');

  // Asisten's map moves: {aksi: 'mor'} from a twin leaves it and flies into that MOR; on the map too; {aksi: 'peta'} goes home
  const gerak = (page, cmd) => page.evaluate(c => bpt.live.twin.perintah(c), cmd);
  await gerak(page, {aksi: 'mor', mor: 5}); await onMap(page); await onLevel(page, 5); await page.waitForTimeout(1800);
  s = await state(page);
  check(!s.twin && s.judul === 'MOR 5' && s.pins.join() === 'GKS' && s.bpts.join() === 'PT Gerbangkertosusila Gas', 'mor from a twin: MOR 5, its pin and card: ' + JSON.stringify(s));
  await gerak(page, {aksi: 'mor', mor: 1}); await onLevel(page, 1); await page.waitForTimeout(1800);
  s = await state(page);
  check(s.judul === 'MOR 1' && s.pins.join() === 'MBD', 'mor on the map flies to MOR 1: ' + JSON.stringify(s));
  await gerak(page, {aksi: 'peta'}); await onLevel(page, 0);
  s = await state(page);
  check(s.judul === 'ID' && s.mors.length === 8 && !s.bpts.length, 'peta on the map: Indonesia: ' + JSON.stringify(s));
  await gerak(page, {aksi: 'stasiun', stasiun: 2, bpt: MBD}); await onTwin(page, MBD);
  await gerak(page, {aksi: 'peta'}); await onMap(page); await onLevel(page, 0);
  s = await state(page);
  check(!s.twin && s.judul === 'ID' && s.mors.length === 8 && !s.peta, 'peta from a twin: Indonesia: ' + JSON.stringify(s));
  check(!(await page.evaluate(() => LOG.alerts.length)), 'map moves: no alert: ' + (await page.evaluate(() => LOG.alerts)));
  await gerak(page, {aksi: 'stasiun', stasiun: 5, bpt: SMD}); await onTwin(page, SMD);

  // route options switch sites; an unreadable BPT changes nothing
  await page.evaluate(n => ctl.tampil({plant_floor: n}), MBD);
  await onTwin(page, MBD);
  check((await state(page)).site.includes(MBD), 'tampil({plant_floor}) switches BPT');
  await page.evaluate(() => ctl.tampil({plant_floor: 'PT Lain'}));
  await page.waitForTimeout(2500);
  s = await state(page);
  check(s.twin && s.site.includes(MBD) && !s.clouds, 'an unreadable BPT keeps the current one, clouds open: ' + JSON.stringify(s));

  // realtime: an event for the active BPT refetches its snapshot; one for another BPT does not
  const before = await page.evaluate(() => LOG.xcall.length);
  await page.evaluate(n => { emit({plant_floor: n}); emit({plant_floor: 'PT Sumedang Indah'}); }, MBD);
  await page.waitForTimeout(700);
  const after = await page.evaluate(n => LOG.xcall.slice(n), before);
  check(after.join() === `bpt.api.twin_snapshot ${MBD}`, 'bpt_twin refetches the active BPT only: ' + after);
  const subs = await page.evaluate(() => LOG.subs);
  check(subs.filter(x => x.includes(MBD)).length === 1 && subs.filter(x => x.includes(SMD)).length === 1, 'visible BPT rooms subscribed (once each, the queue skips joined rooms): ' + subs);

  await page.evaluate(() => { ctl.jeda(); return ctl.tampil(null); });
  check((await page.evaluate(() => MAXC)) <= 2, 'never more than 2 WebGL canvases: ' + (await page.evaluate(() => MAXC)));
  check(!(await state(page)).clouds, 'clouds end open');
  check(!page.errs.length, 'no console errors (Pertamina): ' + page.errs.slice(0, 4));
  await page.close();

  // Pertamina with its registered list (bpt/terdaftar.json, via bpt.api.peta): every MOR 3 BPT with coordinates is a pin, a map copy of Sumedang with
  // its own numbers (Jesse 2026-10-22); hovering a pin shows its card; the header's search finds one by name and dives into
  // its default (19-station) twin, which links to none of Sumedang's records
  page = await open('?roles=Pertamina');
  await onMap(page); await onLevel(page, 0); await page.waitForTimeout(800);
  const tabung3 = await page.evaluate(() => +document.querySelectorAll('.bpt-live-host')[1].shadowRoot.querySelector('.kartu.mor[data-mor="3"] .g span:nth-child(2) b').textContent.replace(/\./g, ''));
  check(tabung3 > 60000, 'MOR 3 card: the copies add up (tabung): ' + tabung3);
  await tap(page, '.kartu.mor', 'MOR 3'); await onLevel(page, 3); await page.waitForTimeout(1800);
  s = await state(page);
  check(s.bpts.length > 80 && s.bpts.includes(SMD) && s.bpts.includes('PT BUDI GAS UTAMA') && s.bpts.includes('PT KUWERA PANDU KARYA'),
    'MOR 3: Sumedang and the copies as pins: ' + s.bpts.length);
  const kartuBpt = () => page.evaluate(() => [...document.querySelectorAll('.bpt-live-host')[1].shadowRoot.querySelectorAll('.kartu.bpt')].filter(d => d.style.display !== 'none').map(d => d.querySelector('b.n').textContent));
  check(!(await kartuBpt()).length, 'no BPT card until a pin is hovered');
  const titik = await page.evaluate(n => { const p = [...document.querySelectorAll('.bpt-live-host')[1].shadowRoot.querySelectorAll('.pin')].find(d => d.querySelector('.nama').textContent === n);
    const r = p.querySelector('i').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }, SMD);
  await page.mouse.move(...titik); await page.waitForTimeout(300);
  check((await kartuBpt()).length === 1, 'hovering a pin shows one card: ' + (await kartuBpt()));
  await page.mouse.move(700, 840); await page.waitForTimeout(300);
  check(!(await kartuBpt()).length, 'moving off hides it again');
  await page.screenshot({path: OUT + 'peta_salinan.jpg', type: 'jpeg', quality: 85});
  const cari = page.locator('.cari input');
  await cari.fill('budi'); await page.waitForTimeout(200);
  const hasil = await page.evaluate(() => [...document.querySelectorAll('.bpt-live-host')[1].shadowRoot.querySelectorAll('.hasil li b')].map(b => b.textContent));
  check(hasil.includes('PT BUDI GAS UTAMA'), 'search "budi" lists PT BUDI GAS UTAMA: ' + hasil);
  await page.screenshot({path: OUT + 'peta_cari.jpg', type: 'jpeg', quality: 85});
  const xBefore = await page.evaluate(() => LOG.xcall.length);
  await cari.press('Enter');
  await onTwin(page, 'PT BUDI GAS UTAMA'); await page.waitForTimeout(1200);
  const tw = await page.evaluate(() => { const r = document.querySelector('.bpt-live-host').shadowRoot;
    return {site: r.getElementById('siteId').innerText, tab: r.getElementById('tabSt')?.textContent, kpi: r.querySelector('.kpi b')?.textContent, links: r.querySelectorAll('[data-open]').length}; });
  check(/Stasiun 19/.test(tw.tab) && tw.kpi && tw.kpi !== '1.547' && !tw.links,
    'a copy: the default (19-station) twin, its own numbers, no links to Sumedang\'s records: ' + JSON.stringify(tw));
  // its template is a BPT on the default twin: the stubs' MOR 3 has only Sumedang (TWIN_SENDIRI), so the first other one
  check((await page.evaluate(n => LOG.xcall.slice(n), xBefore)).join() === 'bpt.api.twin_snapshot ' + MBD, 'a copy of MOR 3 reads a default-twin template\'s snapshot (MBD)');
  const pc = await pinTwin(page);
  check(namaSendiri(pc), 'a copy: its own §7 station names: ' + JSON.stringify(pc));
  check((await page.evaluate(() => LOG.subs)).every(x => !x.includes('BUDI')), 'copies are not subscribed to (no Plant Floor)');
  await kembali(page); await onMap(page); await onLevel(page, 3);
  check((await state(page)).judul === 'MOR 3', 'Kembali on a copy lands on MOR 3');
  check(!page.errs.length, 'no console errors (copies): ' + page.errs.slice(0, 4));
  await page.close();

  // a Pertamina MOR user with 2 BPTs in MOR 3: starts inside MOR 3, no way out to Indonesia, no MOR cards
  page = await open('?mor=3&dua=1');
  await onMap(page); await onLevel(page, 3); await page.waitForTimeout(800);
  s = await state(page);
  check(s.map && s.judul === 'MOR 3' && s.bpts.sort().join('|') === [BTC, SMD].sort().join('|') && !s.mors.length,
    'MOR user: its MOR, both BPTs (escaped), no MOR cards: ' + JSON.stringify(s));
  await page.screenshot({path: OUT + 'peta_mor3_user.jpg', type: 'jpeg', quality: 85});
  await tap(page, '.pin', SMD); await onTwin(page, SMD);
  await petaPill(page); await onMap(page); await onLevel(page, 3);
  s = await state(page);
  check(s.judul === 'MOR 3' && !s.mors.length, 'MOR user: Peta returns to its MOR, not Indonesia: ' + JSON.stringify(s));
  // another MOR is refused with an alert, on the map and on a twin; its own MOR is fine
  await page.evaluate(() => bpt.live.twin.perintah({aksi: 'mor', mor: 5})); await page.waitForTimeout(1800);
  s = await state(page);
  check(s.judul === 'MOR 3' && (await page.evaluate(() => LOG.alerts)).join() === 'MOR tidak ditemukan: 5', 'MOR user: MOR 5 refused on the map: ' + JSON.stringify(s));
  await tap(page, '.pin', SMD); await onTwin(page, SMD);
  await page.evaluate(() => bpt.live.twin.perintah({aksi: 'mor', mor: 1})); await page.waitForTimeout(1500);
  s = await state(page);
  check(s.twin && s.site.includes(SMD) && (await page.evaluate(() => LOG.alerts.length)) === 2, 'MOR user: MOR 1 refused on a twin, twin stays: ' + JSON.stringify(s));
  await page.evaluate(() => bpt.live.twin.perintah({aksi: 'mor', mor: 3})); await onMap(page); await onLevel(page, 3);
  check((await state(page)).judul === 'MOR 3', 'MOR user: its own MOR from a twin');
  check(!page.errs.length, 'no console errors (MOR user): ' + page.errs.slice(0, 4));
  await page.close();

  // a Pertamina MOR 3 user sees only Sumedang: its MOR's copies still work, on Sumedang's snapshot, by role on the default twin
  page = await open('?mor=3&roles=' + encodeURIComponent('Pertamina MOR'));
  await onMap(page); await onLevel(page, 3); await page.waitForTimeout(1800);
  check((await state(page)).bpts.length > 80, 'MOR 3 user with the list: the copies as pins');
  await page.locator('.cari input').fill('budi'); await page.waitForTimeout(200);
  const xMor = await page.evaluate(() => LOG.xcall.length);
  await page.locator('.cari input').press('Enter');
  await onTwin(page, 'PT BUDI GAS UTAMA'); await page.waitForTimeout(1200);
  check((await page.evaluate(n => LOG.xcall.slice(n), xMor)).join() === 'bpt.api.twin_snapshot ' + SMD, 'MOR 3 user: a copy falls back to Sumedang\'s snapshot');
  const pm = await pinTwin(page);
  check(namaSendiri(pm), 'MOR 3 user: the copy names its stations itself: ' + JSON.stringify(pm));
  check(!page.errs.length, 'no console errors (MOR 3 user, copies): ' + page.errs.slice(0, 4));
  await page.close();

  // one BPT (an owner, an operator, or a MOR user whose MOR has one): straight in, no map, no Peta pill
  for (const q of ['?n=1', '?mor=3']) {
    page = await open(q);
    await onTwin(page, SMD); await page.waitForTimeout(800);
    s = await state(page);
    check(s.twin && !s.map && !s.peta && !s.bpts.length, `${q}: its twin, no map, no Peta: ` + JSON.stringify(s));
    // Sumedang keeps its own twin (TWIN_SENDIRI), 18 stations in its own order (Jesse 2026-10-29)
    const ps = await pinTwin(page);
    check(Object.keys(ps).length === 18 && ps[7] === 'Stamping' && ps[11] === 'Sandblast' && ps[12] === 'Tebal Plat' && ps[13] === 'Cek Bagian Dalam'
      && ps[15] === 'Pasang Katup' && ps[18] === 'Timbang Akhir', `${q}: Sumedang's own 18 stations: ` + JSON.stringify(ps));
    // Asisten's map moves do nothing but say why
    await page.evaluate(() => { bpt.live.twin.perintah({aksi: 'peta'}); bpt.live.twin.perintah({aksi: 'mor', mor: 3}); }); await page.waitForTimeout(1200);
    s = await state(page);
    const al = await page.evaluate(() => LOG.alerts);
    check(s.twin && !s.map && al.length === 2 && al.every(a => a === 'Peta hanya untuk lebih dari satu BPT'), `${q}: map moves only alert: ` + JSON.stringify({s, al}));
    check(!page.errs.length, `no console errors (${q}): ` + page.errs.slice(0, 4));
    await page.close();
  }

  // Asisten's chat opening (a stand-in #bpt-asisten, 400 px at the right) moves nothing on the map
  page = await open('');
  await onMap(page); await onLevel(page, 0); await page.waitForTimeout(1500);
  const letak = () => page.evaluate(() => [...document.querySelectorAll('.bpt-live-host')[1].shadowRoot.querySelectorAll('.kartu, .pin')]
    .filter(d => d.style.display !== 'none').map(d => d.getBoundingClientRect()).map(r => Math.round(r.left) + ',' + Math.round(r.top)).join(' '));
  const sebelum = await letak();
  await page.evaluate(() => {
    const h = document.createElement('div'); h.id = 'bpt-asisten'; document.body.append(h);
    h.attachShadow({mode: 'open'}).innerHTML = '<div class="panel open" style="position:fixed;right:20px;bottom:104px;width:400px;height:640px;z-index:9"></div>';
  });
  await page.waitForTimeout(1500);
  check(sebelum && (await letak()) === sebelum, 'chat open: the map and its cards stay where they were');
  await page.screenshot({path: OUT + 'peta_asisten.jpg', type: 'jpeg', quality: 85});
  check(!page.errs.length, 'no console errors (chat open): ' + page.errs.slice(0, 4));
  await page.close();

  // a route option opens that BPT directly; none readable: a plain message
  page = await open('?pf=' + encodeURIComponent(AMB));
  await onTwin(page, AMB);
  s = await state(page);
  check(s.twin && s.site.includes(AMB) && s.peta, 'route option opens a BPT directly: ' + JSON.stringify(s));
  await page.close();
  page = await open('?n=0');
  await page.waitForTimeout(1500);
  s = await state(page);
  check(!s.twin && !s.map && /Belum ada BPT/.test(s.kosong), 'no BPT: a plain message: ' + JSON.stringify(s));
  await page.close();

  // the copy's "Data per" badge: none outside mode salinan, the time on a copy, a warning when over 10 minutes behind
  const lencana = page => page.evaluate(() => { const b = document.querySelectorAll('.bpt-live-host')[2].shadowRoot.querySelector('.data-per');
    return b ? {teks: b.textContent, peringatan: b.classList.contains('peringatan')} : null; });
  page = await open('');
  await onMap(page); await page.waitForTimeout(500);
  check((await lencana(page)) === null, 'no Data per badge outside the copy: ' + JSON.stringify(await lencana(page)));
  check(page.errs.length === 0, 'no console errors (badge, cloud): ' + page.errs.slice(0, 4));
  await page.close();
  page = await open('?salinan=10:05');
  await onMap(page); await page.waitForTimeout(500);
  let b = await lencana(page);
  check(b?.teks === 'Data per 10:05' && !b.peringatan, 'copy: Data per 10:05: ' + JSON.stringify(b));
  await page.close();
  page = await open('?salinan=10:05&jeda=25');
  await onMap(page); await page.waitForTimeout(500);
  b = await lencana(page);
  check(b?.teks === 'Data tertunda · Data per 10:05' && b.peringatan, 'copy 25 min behind: a warning: ' + JSON.stringify(b));
  await page.close();

  // map copies take their template only from sample BPTs (data_contoh), and a real bengkel named like a registered BPT
  // (other case and spacing, bengkel.lipat_nama's fold) is that BPT: no copy, no dot beside it (Abel 2026-11-06)
  const lipat = t => t.split(/\s+/).filter(Boolean).join(' ').toUpperCase();
  page = await open('?roles=Pertamina&nyata=1');
  await onMap(page); await onLevel(page, 0); await page.waitForTimeout(800);
  await tap(page, '.kartu.mor', 'MOR 3'); await onLevel(page, 3); await page.waitForTimeout(1800);
  s = await state(page);
  check(s.bpts.filter(n => lipat(n) === 'PT BUDI GAS UTAMA').length === 1, 'a real bengkel named like a registered BPT: one pin: ' + s.bpts.filter(n => /budi/i.test(n)));
  check(!(await page.evaluate(() => [...document.querySelectorAll('.bpt-live-host')[1].shadowRoot.querySelectorAll('.titik .nama b')].some(b => /budi/i.test(b.textContent)))),
    'no registered dot beside the real bengkel');
  let xAwal = await page.evaluate(() => LOG.xcall.length);
  await tap(page, '.pin', 'PT KUWERA PANDU KARYA'); await onTwin(page, 'PT KUWERA PANDU KARYA');
  // a sample BPT on the default twin (MBD; Sumedang has its own twin), never the real bengkel listed first
  check((await page.evaluate(n => LOG.xcall.slice(n), xAwal)).join() === 'bpt.api.twin_snapshot ' + MBD,
    'a copy reads a sample default-twin BPT (MBD), never the real bengkel listed first: ' + (await page.evaluate(n => LOG.xcall.slice(n), xAwal)));
  check(!page.errs.length, 'no console errors (real bengkel): ' + page.errs.slice(0, 4));
  await page.close();
  page = await open('?roles=Pertamina&nyata=hanya');
  await onMap(page); await onLevel(page, 0); await page.waitForTimeout(800);
  await tap(page, '.kartu.mor', 'MOR 3'); await onLevel(page, 3); await page.waitForTimeout(1800);
  s = await state(page);
  check(s.bpts.join() === 'PT Bengkel Nyata', 'no sample BPT: no map copies: ' + s.bpts.length);
  check(!page.errs.length, 'no console errors (no sample BPT): ' + page.errs.slice(0, 4));
  await page.close();

  // a deactivated bengkel: its dot greyed with "Nonaktif" on its card, and a "Nonaktif" badge on its twin only
  const tanda = page => page.evaluate(() => document.querySelectorAll('.bpt-live-host')[2].shadowRoot.querySelector('.nonaktif')?.textContent ?? null);
  page = await open('?nonaktif=MBD');
  await onMap(page); await onLevel(page, 0); await page.waitForTimeout(800);
  check((await tanda(page)) === null, 'no Nonaktif badge on the map');
  await tap(page, '.kartu.mor', 'MOR 1'); await onLevel(page, 1); await page.waitForTimeout(1800);
  const pinNa = await page.evaluate(() => { const r = document.querySelectorAll('.bpt-live-host')[1].shadowRoot, p = r.querySelector('.pin');
    return {kelas: p.classList.contains('nonaktif'), kartu: [...r.querySelectorAll('.kartu.bpt')].map(k => k.textContent).join('|')}; });
  check(pinNa.kelas && /Nonaktif/.test(pinNa.kartu), 'a nonaktif pin: greyed, "Nonaktif" on its card: ' + JSON.stringify(pinNa));
  await page.screenshot({path: OUT + 'peta_nonaktif.jpg', type: 'jpeg', quality: 85});
  await tap(page, '.pin', MBD); await onTwin(page, MBD);
  check((await tanda(page)) === 'Nonaktif', 'a nonaktif twin shows the Nonaktif badge: ' + (await tanda(page)));
  await page.screenshot({path: OUT + 'peta_nonaktif_twin.jpg', type: 'jpeg', quality: 85});
  await petaPill(page); await onMap(page); await onLevel(page, 0);
  check((await tanda(page)) === null, 'back on the map: the badge is gone');
  await page.evaluate(n => bpt.live.twin.perintah({aksi: 'stasiun', stasiun: 2, bpt: n}), AMB); await onTwin(page, AMB);
  check((await tanda(page)) === null, 'an active BPT: no badge');
  const pinAktif = await page.evaluate(() => document.querySelectorAll('.bpt-live-host')[1].shadowRoot.querySelectorAll('.pin.nonaktif').length);
  check(pinAktif === 1, 'only the deactivated pin is nonaktif: ' + pinAktif);
  check(!page.errs.length, 'no console errors (nonaktif): ' + page.errs.slice(0, 4));
  await page.close();
  // a copy of a deactivated template is not nonaktif itself
  page = await open('?roles=Pertamina&nonaktif=SMD');
  await onMap(page); await onLevel(page, 0); await page.waitForTimeout(800);
  await tap(page, '.kartu.mor', 'MOR 3'); await onLevel(page, 3); await page.waitForTimeout(1800);
  const naMor3 = await page.evaluate(() => [...document.querySelectorAll('.bpt-live-host')[1].shadowRoot.querySelectorAll('.pin.nonaktif .nama')].map(n => n.textContent));
  check(naMor3.join() === SMD, 'copies of a nonaktif template stay active: ' + naMor3.slice(0, 4));
  await tap(page, '.pin', 'PT KUWERA PANDU KARYA'); await onTwin(page, 'PT KUWERA PANDU KARYA');
  check((await tanda(page)) === null, 'a copy\'s twin: no Nonaktif badge');
  await page.close();
  // bpt.api.peta refused and handled by Frappe (Abel 2026-12-01: frappe.xcall never settled, the mark stayed up): the mark
  // lifts and the page says so; the next show tries again
  page = await open('?gagal=1');
  await page.waitForTimeout(2500);
  const gagal = await page.evaluate(() => ({awan: document.querySelectorAll('.bpt-live-host')[2].shadowRoot.querySelector('.awan').className,
    kosong: document.querySelectorAll('.bpt-live-host')[2].shadowRoot.querySelector('.kosong')?.textContent || ''}));
  check(!gagal.awan.includes('tutup') && gagal.kosong === 'BPT Live belum bisa dimuat.', 'peta refused: the mark lifts with a message: ' + JSON.stringify(gagal));
  const n0 = await page.evaluate(() => LOG.xcall.filter(x => x.startsWith('bpt.api.peta')).length);
  await page.evaluate(() => ctl.tampil(null)).catch(() => {});
  check((await page.evaluate(() => LOG.xcall.filter(x => x.startsWith('bpt.api.peta')).length)) === n0 + 1, 'the next show asks bpt.api.peta again');
  await page.close();
} finally { await browser.close(); }
console.log(fails.length ? 'FAIL\n- ' + fails.join('\n- ') : 'petatest ok');
process.exitCode = fails.length ? 1 : 0;
