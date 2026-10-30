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
const out = {}, fails = [], check = (ok, what) => { if (!ok) fails.push(what); };
const pinsBy = () => Object.fromEntries([...document.getElementById('host').shadowRoot.querySelectorAll('.pin')]   // station number (or icon) -> label
  .map(p => [p.querySelector('.n')?.textContent, p.querySelector('.t')?.textContent]));
try {
  for (const mode of ['data', 'sim', 'peran']) {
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
    if (mode === 'peran') {
      // records go to the twin station of their role (kunci), not of their number (Jesse 2026-10-29)
      const p = await page.evaluate(`(${pinsBy})()`);
      check(p[9] === 'X Sandblast Uji', 'kunci blast (no 9) labels the sandblaster, twin station 9: ' + p[9]);
      check(p[8] === 'Uji Hidrostatik' && p[3] === 'Evakuasi Gas', 'kunci hydro (no 3) labels the uji tekan, twin 8; twin 3 keeps its name: ' + [p[3], p[8]]);
      check(p[16] === 'Seal Tape Katup · Gangguan' && p[10] === 'Pemeriksaan Ketebalan Plat Body Tabung',
        'kunci seal (no 10, Sumedang\'s Seal Tape Katup) labels the seal tape station, twin 16, with its status; twin 10 keeps its name: ' + [p[10], p[16]]);
      check(p[13] === 'Penambahan Plat Balancer' && !Object.values(p).some(t => /Tebal Cat/.test(t)) && Object.values(p).filter(t => /Gangguan/.test(t)).length === 1,
        'kunci tebalcat (a 14-station role the default twin lacks) changes no station, not even its status: ' + JSON.stringify(p));
      // the Asisten names records by number: stasiun 10 opens the seal tape station, 3 the uji tekan, each with its record's
      // count; 13 matched nothing
      const panel = () => page.evaluate(() => document.getElementById('host').shadowRoot.getElementById('panel').innerText.replace(/\s+/g, ' '));
      r.perintah = await page.evaluate(() => [twin.perintah({aksi: 'stasiun', stasiun: 13}), twin.perintah({aksi: 'stasiun', stasiun: 10})]);
      await page.waitForTimeout(1400);
      const p16 = await panel();
      r.perintah.push(await page.evaluate(() => twin.perintah({aksi: 'stasiun', stasiun: 3})));
      await page.waitForTimeout(1400);
      const p8 = await panel();
      check(r.perintah.join() === 'false,true,true' && /Stasiun 16 .*Seal Tape Katup/i.test(p16) && /Diproses hari ini 99\b/.test(p16)
        && /Stasiun 8 .*Uji Hidrostatik/i.test(p8) && /Diproses hari ini 777\b/.test(p8),
        'perintah stasiun 10 → twin 16 with per_station[10], 3 → twin 8 with per_station[3]; 13 refused: ' + r.perintah + ' ' + p16.slice(0, 160) + ' | ' + p8.slice(0, 160));
    }
    if (mode === 'data') {
      const pd = await page.evaluate(`(${pinsBy})()`);
      check(pd[16] === 'Seal Tape Valve' && pd[17] === 'Pasangan Valve' && pd[19] === 'Penimbangan Akhir · Uji Kualitas Cat' && !Object.values(pd).some(t => /Seal tape · valve tirus/.test(t)),
        'station 16 is the seal tape station (its own pin, no seal tape label at Pasangan Valve, now 17): ' + [pd[16], pd[17], pd[19]]);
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
      r.perintah = await page.evaluate(() => [{aksi: 'stasiun', stasiun: 16}, {aksi: 'stasiun', stasiun: 0}, {aksi: 'stasiun', stasiun: 99},
        {aksi: 'stasiun', stasiun: '3; alert(1)'}, {aksi: 'terbang'}].map(c => twin.perintah(c)));
      await page.waitForTimeout(1400);
      r.perintahPanel = await page.evaluate(() => document.getElementById('host').shadowRoot.getElementById('panel').innerText.replace(/\s+/g, ' ').slice(0, 80));
      check(r.perintah.join() === 'true,false,false,false,false' && /Stasiun 16 .*Seal Tape Valve/i.test(r.perintahPanel), 'perintah stasiun 16 opens the seal tape station, bad input refused: ' + r.perintah + ' ' + r.perintahPanel);
      const view = {x: 300, y: 200, width: 600, height: 400}, shot = () => page.screenshot({clip: view});
      const z0 = await shot();
      r.zoomMasuk = await page.evaluate(() => twin.perintah({aksi: 'zoom_masuk', kali: 2})); await page.waitForTimeout(1000);
      const z1 = await shot();
      r.zoomMoved = Buffer.compare(z0, z1) !== 0;
      r.views = [await page.evaluate(() => twin.perintah({aksi: 'denah'}))]; await page.waitForTimeout(1600);
      // in the plan view, station 16's pin stands in the ruang ganti (plan x 12.2..17.2, y -0.8..6.6): its plan point from the
      // pins of stations 1 (-0.4, -6.4) and 13 (-14.6, 8.6), whose screen points scale linearly with the plan seen from above
      const at = await page.evaluate(() => Object.fromEntries([...document.getElementById('host').shadowRoot.querySelectorAll('.pin')]
        .map(p => [p.querySelector('.n')?.textContent, [parseFloat(p.style.left), parseFloat(p.style.top)]])));
      const sx = (at[13][0] - at[1][0]) / -14.2, sy = (at[13][1] - at[1][1]) / 15;
      r.seal16 = [-.4 + (at[16][0] - at[1][0]) / sx, -6.4 + (at[16][1] - at[1][1]) / sy].map(v => +v.toFixed(2));
      check(r.seal16[0] > 12.2 && r.seal16[0] < 17.2 && r.seal16[1] > -.8 && r.seal16[1] < 6.6, 'station 16 stands in the ruang ganti: plan ' + r.seal16);
      r.views.push(await page.evaluate(() => twin.perintah({aksi: 'zoom_keluar', kali: 9}))); await page.waitForTimeout(1600);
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
    } else if (mode === 'sim') {
      await page.screenshot({path: OUT + 'twintest_sim.jpg', type: 'jpeg', quality: 85});
    }
    r.errors = errs;
    out[mode] = r;
    await page.close();
  }
  console.log(JSON.stringify(out, null, 1));
  for (const m in out) check(!out[m].errors.length, `no errors (${m}): ` + out[m].errors.slice(0, 4));
  console.log(fails.length ? 'FAIL\n- ' + fails.join('\n- ') : 'twintest ok');
  process.exitCode = fails.length ? 1 : 0;
} finally { await browser.close(); }
