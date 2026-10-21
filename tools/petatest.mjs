// Test BPT Live's map + cloud switch (bpt.live.halaman) from the built bundle, outside Frappe, with stubbed xcall/realtime:
// Pertamina opens on Indonesia with a sea label per MOR and no pins (~600 BPTs would bury it); a MOR label flies into that
// MOR and shows only its pins, each with its card; a pin dives into its BPT; a BPT card dives into the twin; Peta brings back Indonesia; Beranda goes from a MOR or a twin straight to Indonesia, and from there to Desk; Asisten's camera commands enter (or switch to) the
// right BPT from any level; route options switch sites; a Pertamina MOR user stays on its MOR; 1 BPT has no map; at most
// 2 WebGL canvases at once; the clouds always end open. Run `bench build --app bpt` first. Stills to out/peta_*.jpg.
import {chromium} from 'playwright-core';
import {existsSync, mkdirSync, readdirSync, statSync} from 'fs';

const APP = new URL('../bpt/public/', import.meta.url).pathname, OUT = new URL('out/', import.meta.url).pathname;
const BUNDLE = readdirSync(APP + 'dist/js').filter(f => /^bpt_live\.bundle\.[^.]+\.js$/.test(f)).map(f => APP + 'dist/js/' + f)
  .sort((a, b) => statSync(b).mtimeMs - statSync(a).mtimeMs)[0];
const serve = route => {   // petatest.html as index.html, the newest built bundle, the app's images under /assets/bpt/
  const f = new URL(route.request().url()).pathname.slice(1);
  const p = f === 'index.html' ? new URL('petatest.html', import.meta.url).pathname : f === 'bpt_live.bundle.js' ? BUNDLE : APP + f.replace(/^assets\/bpt\//, '');
  return existsSync(p) ? route.fulfill({path: p}) : route.fulfill({status: 404});
};
const exe = process.env.HOME + '/Library/Caches/ms-playwright/chromium-1228/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing';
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
    map: shown(pt) && !!pt.shadowRoot, mors: vis('.kartu.mor'), bpts: vis('.kartu.bpt'),
    pins: [...(pt.shadowRoot?.querySelectorAll('.pin') || [])].filter(d => d.style.display !== 'none').map(d => d.querySelector('b').textContent).sort(),
    judul: pt.shadowRoot?.querySelector('.net .id')?.textContent || '', routes: LOG.routes.length,
    peta: getComputedStyle(ui.shadowRoot.querySelector('.peta')).display !== 'none', clouds: ui.shadowRoot.querySelector('.awan').classList.contains('tutup'),
    kosong: ui.shadowRoot.querySelector('.kosong')?.textContent || '', panel: tw.shadowRoot?.getElementById('panel')?.innerText.replace(/\s+/g, ' ').slice(0, 120) || '',
  };
});
const settle = (page, fn, ms = 9000) => page.waitForFunction(fn, null, {timeout: ms}).catch(() => {});
const onTwin = (page, name) => settle(page, `(() => { const [tw,,ui] = document.querySelectorAll('.bpt-live-host'); return tw.style.display !== 'none' && (tw.shadowRoot?.getElementById('siteId')?.textContent || '').includes(${JSON.stringify(name)}) && !ui.shadowRoot.querySelector('.awan').classList.contains('tutup'); })()`);
const onMap = page => settle(page, `(() => { const [tw, pt, ui] = document.querySelectorAll('.bpt-live-host'); return pt.style.display !== 'none' && tw.style.display === 'none' && !ui.shadowRoot.querySelector('.awan').classList.contains('tutup'); })()`);
// a level has settled when its cards are on screen: Indonesia shows MOR cards, a MOR its BPT cards
const onLevel = (page, mor) => settle(page, `(() => { const pt = document.querySelectorAll('.bpt-live-host')[1].shadowRoot; const v = s => [...pt.querySelectorAll(s)].some(d => d.style.display !== 'none');
  return ${mor ? `pt.querySelector('.net .id').textContent === 'MOR ${mor}' && v('.kartu.bpt') && !v('.kartu.mor')` : `v('.kartu.mor') && !v('.kartu.bpt')`}; })()`);
const tap = (page, sel, text) => page.evaluate(([sel, text]) => [...document.querySelectorAll('.bpt-live-host')[1].shadowRoot.querySelectorAll(sel)]
  .find(d => d.querySelector('b.n')?.textContent === text).click(), [sel, text]);
const beranda = page => page.evaluate(() => document.querySelectorAll('.bpt-live-host')[2].shadowRoot.querySelector('.rumah').click());
const petaPill = page => page.evaluate(() => document.querySelectorAll('.bpt-live-host')[2].shadowRoot.querySelector('.peta').click());

try {
  // Pertamina, 8 BPTs: Indonesia first, a card per MOR
  let page = await open('');
  await onMap(page); await onLevel(page, 0); await page.waitForTimeout(800);
  let s = await state(page);
  check(s.map && !s.twin && s.mors.join() === 'MOR 1,MOR 2,MOR 3,MOR 4,MOR 5,MOR 6,MOR 7,MOR 8' && !s.bpts.length && s.judul === 'ID' && !s.peta && !s.clouds,
    'Indonesia first: 8 MOR cards, no BPT cards, no pills: ' + JSON.stringify(s));
  check(!s.pins.length, 'Indonesia: no pins, only the MOR labels: ' + s.pins);
  await page.screenshot({path: OUT + 'peta_indonesia.jpg', type: 'jpeg', quality: 85});

  // MOR 1's card flies into MOR 1: its one BPT
  await tap(page, '.kartu.mor', 'MOR 1'); await onLevel(page, 1); await page.waitForTimeout(1800);   // the flight takes 1.6 s
  s = await state(page);
  check(s.bpts.join() === MBD && s.pins.join() === 'MBD' && !s.mors.length && s.judul === 'MOR 1', 'MOR 1 level: only its pin and card: ' + JSON.stringify(s));
  await page.screenshot({path: OUT + 'peta_mor1.jpg', type: 'jpeg', quality: 85});

  // its card dives into the twin
  await tap(page, '.kartu.bpt', MBD); await onTwin(page, MBD);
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

  // Beranda inside a MOR flies back out to Indonesia, and stays in BPT Live
  await tap(page, '.kartu.mor', 'MOR 3'); await onLevel(page, 3);
  check((await state(page)).bpts.join() === SMD, 'MOR 3 shows Sumedang');
  await beranda(page); await onLevel(page, 0);
  s = await state(page);
  check(s.mors.length === 8 && s.judul === 'ID' && !s.routes, 'Beranda in a MOR flies back out to Indonesia: ' + JSON.stringify(s));

  // Beranda on a twin opens Indonesia at once, not the BPT's MOR pulling back
  await tap(page, '.kartu.mor', 'MOR 3'); await onLevel(page, 3); await page.waitForTimeout(1800);
  await tap(page, '.kartu.bpt', SMD); await onTwin(page, SMD);
  await beranda(page); await onMap(page);
  s = await state(page);
  check(s.judul === 'ID' && s.mors.length === 8 && !s.routes, 'Beranda on a twin lands straight on Indonesia: ' + JSON.stringify(s));
  // and on Indonesia, Beranda leaves for the Desk home
  await beranda(page); await page.waitForTimeout(100);
  check((await state(page)).routes === 1, 'Beranda on Indonesia goes to Desk');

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
  check(s.site.includes(SMD) && /Hidrostatik/.test(s.panel), 'cmd.bpt switches BPT and forwards the command: ' + JSON.stringify(s));
  await petaPill(page); await onMap(page);
  await page.evaluate(() => bpt.live.twin.perintah({aksi: 'stasiun', stasiun: 5}));
  await onTwin(page, SMD);
  check((await state(page)).site.includes(SMD), 'perintah on the map enters the last BPT');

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
  check(subs.filter(x => x.includes(MBD)).length === 2 && subs.filter(x => x.includes(SMD)).length === 2, 'visible BPT rooms subscribed (twice): ' + subs);

  await page.evaluate(() => { ctl.jeda(); return ctl.tampil(null); });
  check((await page.evaluate(() => MAXC)) <= 2, 'never more than 2 WebGL canvases: ' + (await page.evaluate(() => MAXC)));
  check(!(await state(page)).clouds, 'clouds end open');
  check(!page.errs.length, 'no console errors (Pertamina): ' + page.errs.slice(0, 4));
  await page.close();

  // a Pertamina MOR user with 2 BPTs in MOR 3: starts inside MOR 3, no way out to Indonesia, no MOR cards
  page = await open('?mor=3&dua=1');
  await onMap(page); await onLevel(page, 3); await page.waitForTimeout(800);
  s = await state(page);
  check(s.map && s.judul === 'MOR 3' && s.bpts.sort().join('|') === [BTC, SMD].sort().join('|') && !s.mors.length,
    'MOR user: its MOR, both BPTs (escaped), no MOR cards: ' + JSON.stringify(s));
  await page.screenshot({path: OUT + 'peta_mor3_user.jpg', type: 'jpeg', quality: 85});
  await tap(page, '.kartu.bpt', SMD); await onTwin(page, SMD);
  await petaPill(page); await onMap(page); await onLevel(page, 3);
  s = await state(page);
  check(s.judul === 'MOR 3' && !s.mors.length, 'MOR user: Peta returns to its MOR, not Indonesia: ' + JSON.stringify(s));
  check(!page.errs.length, 'no console errors (MOR user): ' + page.errs.slice(0, 4));
  await page.close();

  // one BPT (an owner, an operator, or a MOR user whose MOR has one): straight in, no map, no Peta pill
  for (const q of ['?n=1', '?mor=3']) {
    page = await open(q);
    await onTwin(page, SMD); await page.waitForTimeout(800);
    s = await state(page);
    check(s.twin && !s.map && !s.peta && !s.bpts.length, `${q}: its twin, no map, no Peta: ` + JSON.stringify(s));
    check(!page.errs.length, `no console errors (${q}): ` + page.errs.slice(0, 4));
    await page.close();
  }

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
} finally { await browser.close(); }
console.log(fails.length ? 'FAIL\n- ' + fails.join('\n- ') : 'petatest ok');
process.exitCode = fails.length ? 1 : 0;
