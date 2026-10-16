// Round-2 checks: drawn-position jumps per frame on pallets/cart, counts along the line, history order, truck loading.
import {chromium} from 'playwright-core';
import {readFileSync} from 'fs';

const FILE = process.env.HOME + '/Desktop/MotionClone/bpt-live/index.html', DIR = process.env.HOME + '/Desktop/MotionClone/bpt-live/';
const EXE = process.env.HOME + '/Library/Caches/ms-playwright/chromium-1228/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing';
const browser = await chromium.launch({executablePath: EXE, headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu']});
try {
  const page = await browser.newPage({viewport: {width: 1280, height: 720}});
  const errs = []; page.on('pageerror', e => errs.push(e.message));
  await page.addInitScript(() => { let t = 0; const q = []; performance.now = () => t; window.requestAnimationFrame = cb => q.push(cb); window.__step = ms => { t += ms; q.splice(0).forEach(cb => cb(t)); }; });
  await page.route('http://bpt.test/**', route => {
    const f = new URL(route.request().url()).pathname.slice(1) || 'index.html';
    if (f !== 'index.html') return route.fulfill({path: DIR + f});
    let h = readFileSync(FILE, 'utf8'); const i = h.lastIndexOf('</script>');
    h = h.slice(0, i) + '\nwindow.__dbg = {bpt, ST};\n' + h.slice(i);
    return route.fulfill({body: h, contentType: 'text/html'});
  });
  await page.goto('http://bpt.test/index.html'); await page.waitForFunction(() => window.__dbg);
  const res = await page.evaluate(() => {
    const {bpt, ST} = window.__dbg, out = {histInverted: 0, maxStep: {}, monotonicViolations: 0, loads: 0, loadMismatch: 0};
    for (const l of bpt.hist) for (let i = 1; i < l.length; i++) if (l[i - 1].t < l[i].t) { out.histInverted++; break; }
    const prev = new Map();
    let n1 = bpt.trucks[1].n, d1 = bpt.doneLive;
    for (let f = 0; f < 6 * 60 * 60; f++) {                       // 6 sim minutes at 60 fps
      window.__step(1000 / 60);
      for (const c of bpt.cyl) {
        const p = prev.get(c);
        if (p && c.s === p.s && ['bstage', 'gudang', 'stage', 'carry', 'cage'].includes(c.s)) {
          const d = Math.hypot(c.rp.x - p.x, c.rp.y - p.y, c.rp.z - p.z); out.maxStep[c.s] = Math.max(out.maxStep[c.s] || 0, +d.toFixed(3));
        }
        prev.set(c, {s: c.s, x: c.rp.x, y: c.rp.y, z: c.rp.z});
      }
      if (f % 60 === 0) {                                          // counts never go up downstream of PAS
        const pc = k => bpt.processed(k);
        for (let k = 7; k < 14; k++) if (pc(k) < pc(k + 1)) { out.monotonicViolations++; break; }
      }
      const t1 = bpt.trucks[1];
      if (bpt.doneLive !== d1) { out.loads++; if (t1.n - n1 !== bpt.doneLive - d1 && t1.st === 'dock') out.loadMismatch++; }
      n1 = t1.n; d1 = bpt.doneLive;
    }
    out.shipped = bpt.doneLive; out.stations7to14 = [7, 8, 9, 10, 11, 12, 13, 14].map(k => bpt.processed(k));
    return out;
  });
  console.log(JSON.stringify({errors: errs, ...res}, null, 1));
} finally { await browser.close(); }
