// Headless check of the Pertamina view (MotionClone/pertamina-live): both BPT frames load with their own identity, the
// hidden one renders nothing, Peta button → map → other BPT → zoom-out gesture → map → back, with the clouds ending
// open each time; the map's network total is the sum of the cards. Stills to out/pertamina_*.jpg. Real clock.
// Usage: node pertamina_probe.mjs
import {chromium} from 'playwright-core';
import {mkdirSync} from 'fs';

const ROOT = process.env.HOME + '/Desktop/MotionClone/', OUT = new URL('out/', import.meta.url).pathname;
const EXE = process.env.HOME + '/Library/Caches/ms-playwright/chromium-1228/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing';
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: EXE, headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu']});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); };
try {
  const page = await browser.newPage({viewport: {width: 1600, height: 900}});
  const errs = [];
  page.on('pageerror', e => errs.push('pageerror: ' + e.message));
  page.on('console', m => { if (['error', 'assert'].includes(m.type())) errs.push(m.type() + ': ' + m.text()); });
  await page.route('http://pertamina.test/**', route => route.fulfill({path: ROOT + decodeURIComponent(new URL(route.request().url()).pathname.slice(1))}));
  await page.goto('http://pertamina.test/pertamina-live/index.html');
  await page.waitForFunction(() => window.__shell?.F.length === 2 && __shell.F.every(f => f.ready), null, {timeout: 30000});
  const settled = (v, ms = 12000) => page.waitForFunction(v => __shell.view === v && !__shell.busy && !document.getElementById('awan').classList.contains('tutup'), v, {timeout: ms});
  const shown = () => page.evaluate(() => ({map: document.getElementById('peta').classList.contains('on'), frames: __shell.F.map(f => f.el.classList.contains('on'))}));

  // identity: each copy runs its own PLANT
  const id = await page.evaluate(() => __shell.F.map(f => ({code: f.t.PLANT.code, title: f.win.document.title, site: f.win.document.getElementById('siteId')?.textContent, peta: !!f.win.document.querySelector('.tools #peta')})));
  check(id[0].code === 'SMD' && id[1].code === 'CRB', 'codes SMD, CRB: ' + JSON.stringify(id));
  check(id[1].title.startsWith('PT Ciayumajakuning Gas') && id[1].site.includes('PT Ciayumajakuning Gas') && id[0].site.includes('PT Sumedang Indah'), 'names in title and header: ' + JSON.stringify(id));
  check(id.every(x => x.peta), 'Peta button in both twins’ tool column');
  const papan = await page.evaluate(() => __shell.F.map(f => [f.el.srcdoc.includes("'board_bpt.png'"), f.el.srcdoc.includes("'data:image/jpeg")]));
  check(papan[1][0] === false && papan[1][1] === true, 'BPT 2 shows its own board, not BPT 1\'s board_bpt.png: ' + JSON.stringify(papan));

  await page.waitForTimeout(3200);                                     // Sumedang's own intro flight
  await page.screenshot({path: OUT + 'pertamina_bpt1.jpg', type: 'jpeg', quality: 85});
  // the hidden BPT renders nothing (its sim waits), the shown one renders
  const fr0 = await page.evaluate(() => __shell.F.map(f => f.t.frames()));
  await page.waitForTimeout(1000);
  const fr1 = await page.evaluate(() => __shell.F.map(f => f.t.frames()));
  check(fr1[0] > fr0[0] + 10 && fr1[1] === fr0[1], 'shown frame renders, hidden frame does not: ' + JSON.stringify([fr0, fr1]));

  // Peta button → clouds → map
  await page.frameLocator('iframe.bpt.on').locator('#peta').click();
  await page.waitForTimeout(900);
  await page.screenshot({path: OUT + 'pertamina_clouds.jpg', type: 'jpeg', quality: 85});
  await settled(-1);
  let s = await shown();
  check(s.map && !s.frames.some(Boolean), 'Peta: map shown, both BPTs hidden: ' + JSON.stringify(s));
  await page.waitForTimeout(1200);
  const net = await page.evaluate(() => {
    const n = t => +t.replace(/\./g, '').replace(',', '.');
    const cards = [...document.querySelectorAll('.kartu')].map(k => ({name: k.querySelector('.n').textContent, tabung: n(k.querySelectorAll('.r b')[0].textContent), afkir: n(k.querySelectorAll('.r b')[2].textContent), shown: k.style.display !== 'none'}));
    const head = [...document.querySelectorAll('.net .k b')].map(b => n(b.textContent));
    return {cards, head};
  });
  check(net.cards.length === 2 && net.cards.every(c => c.shown && c.tabung > 1000), 'two visible cards with figures: ' + JSON.stringify(net.cards));
  check(net.head[0] === 2 && net.head[1] === net.cards[0].tabung + net.cards[1].tabung && net.head[3] === net.cards[0].afkir + net.cards[1].afkir, 'network total = sum of the cards: ' + JSON.stringify(net));
  await page.screenshot({path: OUT + 'pertamina_map.jpg', type: 'jpeg', quality: 85});

  // tap Cirebon's card → dive in
  await page.locator('.kartu').nth(1).click();
  await settled(1);
  s = await shown();
  check(!s.map && s.frames.join() === 'false,true', 'Cirebon shown alone: ' + JSON.stringify(s));
  await page.waitForTimeout(2200);
  await page.screenshot({path: OUT + 'pertamina_bpt2.jpg', type: 'jpeg', quality: 85});

  // zooming out past the limit opens the map
  await page.mouse.move(700, 500);
  for (let k = 0; k < 60 && (await page.evaluate(() => __shell.view)) === 1; k++) { await page.mouse.wheel(0, 600); await page.waitForTimeout(60); }
  await settled(-1).catch(() => {});
  check((await page.evaluate(() => __shell.view)) === -1, 'scrolling out of a BPT opens the map');

  // and back into Sumedang via its base on the map
  await page.waitForTimeout(400);
  const xy = await page.evaluate(() => { const b = __shell.bases[0], p = b.position.clone(); p.y += 3; p.project(__shell.camera); return [(p.x + 1) / 2 * innerWidth, (1 - p.y) / 2 * innerHeight]; });
  await page.mouse.click(xy[0], xy[1]);
  await settled(0).catch(() => {});
  s = await shown();
  check(!s.map && s.frames.join() === 'true,false', 'tapping the Sumedang base returns there: ' + JSON.stringify(s));
  check(!errs.length, 'no errors: ' + errs.slice(0, 6).join(' | '));
} finally { await browser.close(); }
console.log(fails.length ? 'FAIL\n- ' + fails.join('\n- ') : 'pertamina_probe ok');
process.exitCode = fails.length ? 1 : 0;
