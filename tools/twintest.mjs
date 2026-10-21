// Test the bundled BPT Live twin outside Frappe: data mode, escaping, CSS isolation, taps, pause/resume/dispose.
// Tests the last `bench build --app bpt` (bpt/public/dist); screenshots land in out/.
import {chromium} from 'playwright-core';
import {existsSync, mkdirSync, readdirSync, statSync} from 'fs';

const APP = new URL('../bpt/public/', import.meta.url).pathname, OUT = new URL('out/', import.meta.url).pathname;
const BUNDLE = readdirSync(APP + 'dist/js').filter(f => /^bpt_live\.bundle\.[^.]+\.js$/.test(f)).map(f => APP + 'dist/js/' + f)
  .sort((a, b) => statSync(b).mtimeMs - statSync(a).mtimeMs)[0];
const serve = route => {   // twintest.html as index.html, the newest built bundle, the app's images
  const f = new URL(route.request().url()).pathname.slice(1);
  const p = f === 'index.html' ? new URL('twintest.html', import.meta.url).pathname : f === 'bpt_live.bundle.js' ? BUNDLE : APP + f;
  return existsSync(p) ? route.fulfill({path: p}) : route.fulfill({status: 404});
};
const exe = process.env.HOME + '/Library/Caches/ms-playwright/chromium-1228/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing';
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: exe, headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu']});
const out = {};
try {
  for (const mode of ['data', 'sim']) {
    const page = await browser.newPage({viewport: {width: 1440, height: 860}});
    const errs = []; page.on('response', r => { if (r.status() >= 400) errs.push(r.status() + ' ' + r.url()); }); page.on('pageerror', e => errs.push(e.message)); page.on('console', m => { if (m.type() === 'error' && !m.text().startsWith('Failed to load resource')) errs.push(m.text()); });
    await page.route('http://twin.test/**', serve);
    await page.goto(`http://twin.test/index.html#${mode}`); await page.waitForTimeout(5000);
    const r = await page.evaluate(() => {
      const host = document.getElementById('host'), root = host.shadowRoot, q = s => root.querySelector(s);
      const pinTexts = [...root.querySelectorAll('.pin .t')].map(e => e.textContent);
      return {
        outerCard: getComputedStyle(document.getElementById('probe')).backgroundColor,
        innerCard: getComputedStyle(q('.kpi.card')).backgroundColor,
        innerTable: getComputedStyle(q('table')).color,
        bodyFont: getComputedStyle(document.body).fontFamily,
        kpis: [...root.querySelectorAll('.kpi')].map(k => k.innerText.replace(/\s+/g, ' ')),
        header: q('#siteId').innerText.replace(/\s+/g, ' '), contoh: getComputedStyle(q('#contoh')).display,
        pin8: pinTexts.find(t => t.includes('Uji Tekan')), pins: pinTexts.length,
        canvas: [q('canvas').width, q('canvas').height], stylesInDocument: document.querySelectorAll('style').length,
      };
    });
    if (mode === 'data') {
      // station 8: escaped name, Gangguan chip, open-in-AutoERP link
      await page.evaluate(() => [...document.getElementById('host').shadowRoot.querySelectorAll('.pin')].find(p => p.textContent.includes('Uji Tekan')).click());
      await page.waitForTimeout(400);
      r.panel8 = await page.evaluate(() => document.getElementById('host').shadowRoot.getElementById('panel').innerText.replace(/\s+/g, ' ').slice(0, 300));
      const link = await page.evaluateHandle(() => [...document.getElementById('host').shadowRoot.querySelectorAll('[data-open]')].find(e => e.dataset.open.startsWith('Workstation')));
      await link.evaluate(e => e.scrollIntoView({block: 'center'})); await page.waitForTimeout(100); const box = await link.boundingBox(); await page.mouse.click(box.x + 5, box.y + 5); await page.waitForTimeout(200);
      // station 12 (PERTA PAS) panel: AutoERP retest list
      await page.evaluate(() => [...document.getElementById('host').shadowRoot.querySelectorAll('.pin')].find(p => p.textContent.includes('Penimbangan Tabung')).click());
      await page.waitForTimeout(400);
      r.panel12 = await page.evaluate(() => document.getElementById('host').shadowRoot.getElementById('panel').innerText.replace(/\s+/g, ' ').slice(0, 600));
      await page.screenshot({path: OUT + 'twintest_data.jpg', type: 'jpeg', quality: 85});
      // search fallback + back button
      await page.evaluate(() => { const q = document.getElementById('host').shadowRoot.getElementById('q'); q.value = 'RTB-0000001'; q.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter'})); });
      await page.evaluate(() => document.getElementById('host').shadowRoot.getElementById('back').click());
      r.log = await page.evaluate(() => LOG);
      // Asisten BPT camera commands: a station opens its panel, bad input is refused, zoom and views move the camera
      r.exposed = await page.evaluate(() => window.bpt.live.twin === window.twin);   // the bundle registers the twin
      r.perintah = await page.evaluate(() => [{aksi: 'stasiun', stasiun: 17}, {aksi: 'stasiun', stasiun: 0}, {aksi: 'stasiun', stasiun: 99},
        {aksi: 'stasiun', stasiun: '3; alert(1)'}, {aksi: 'terbang'}].map(c => twin.perintah(c)));
      await page.waitForTimeout(1400);
      r.perintahPanel = await page.evaluate(() => document.getElementById('host').shadowRoot.getElementById('panel').innerText.replace(/\s+/g, ' ').slice(0, 80));
      const view = {x: 300, y: 200, width: 600, height: 400}, shot = () => page.screenshot({clip: view});
      const z0 = await shot();
      r.zoomMasuk = await page.evaluate(() => twin.perintah({aksi: 'zoom_masuk', kali: 2})); await page.waitForTimeout(1000);
      const z1 = await shot();
      r.zoomMoved = Buffer.compare(z0, z1) !== 0;
      r.views = await page.evaluate(() => [twin.perintah({aksi: 'denah'}), twin.perintah({aksi: 'zoom_keluar', kali: 9})]); await page.waitForTimeout(1600);
      await page.screenshot({path: OUT + 'twintest_denah.jpg', type: 'jpeg', quality: 85});
      // zoomed all the way out: 3 wheel notches within 0.6 s ask the page for the Pertamina map (onPeta)
      await page.evaluate(() => twin.perintah({aksi: 'zoom_keluar', kali: 5})); await page.waitForTimeout(2500); await page.mouse.move(700, 430); for (let i = 0; i < 3; i++) { await page.mouse.wheel(0, 200); await page.waitForTimeout(60); }
      r.petaEarly = await page.evaluate(() => LOG.includes('peta'));   // not yet at the limit: plain zoom
      for (let i = 0; i < 12; i++) { await page.mouse.wheel(0, 200); await page.waitForTimeout(60); }
      r.peta = await page.evaluate(() => LOG.includes('peta'));
      r.awal = await page.evaluate(() => twin.perintah({aksi: 'awal'})); await page.waitForTimeout(1400);
      // pause: two canvas captures 600 ms apart must match; resume: they must differ again
      const clip = {x: 420, y: 260, width: 420, height: 300};
      await page.evaluate(() => twin.pause()); await page.waitForTimeout(300); const a = await page.screenshot({clip}); await page.waitForTimeout(600); const b = await page.screenshot({clip});
      r.pausedIdentical = Buffer.compare(a, b) === 0;
      await page.evaluate(() => twin.resume()); await page.waitForTimeout(300); const c = await page.screenshot({clip}); await page.waitForTimeout(600); const d = await page.screenshot({clip});
      r.resumedMoving = Buffer.compare(c, d) !== 0;
      await page.evaluate(() => twin.dispose()); await page.waitForTimeout(300);
      r.afterDispose = await page.evaluate(() => document.getElementById('host').shadowRoot.innerHTML.length);
    } else {
      await page.screenshot({path: OUT + 'twintest_sim.jpg', type: 'jpeg', quality: 85});
    }
    r.errors = errs;
    out[mode] = r;
    await page.close();
  }
  console.log(JSON.stringify(out, null, 1));
} finally { await browser.close(); }
