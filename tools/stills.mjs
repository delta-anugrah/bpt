// Close-up stills of the standalone twin at chosen cameras (plan coords: x east, y north, h up). Usage: node stills.mjs [prefix] -> out/<prefix>_<shot>.jpg
import {chromium} from 'playwright-core';
import {mkdirSync, readFileSync} from 'fs';

const SRC = process.env.HOME + '/Desktop/MotionClone/bpt-live/', OUT = new URL('out/', import.meta.url).pathname, PRE = process.argv[2] || 'still';
const exe = process.env.HOME + '/Library/Caches/ms-playwright/chromium-1228/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing';
const HOOK = '\nwindow.__bpt = {camera, controls, W: (x, y, z = 0) => B(x, y, z)};\n';
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: exe, headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu']});
try {
  const page = await browser.newPage({viewport: {width: 1600, height: 900}});
  page.on('pageerror', e => console.error('PAGE', e.message));
  await page.addInitScript(() => { let t = 0; const q = []; performance.now = () => t; window.requestAnimationFrame = cb => q.push(cb); window.__step = ms => { t += ms; q.splice(0).forEach(cb => cb(t)); }; });
  await page.route('http://bpt.test/**', route => {
    const f = new URL(route.request().url()).pathname.slice(1) || 'index.html';
    if (f !== 'index.html') return route.fulfill({path: SRC + f});
    const h = readFileSync(SRC + f, 'utf8'), i = h.lastIndexOf('</script>');
    return route.fulfill({body: h.slice(0, i) + HOOK + h.slice(i), contentType: 'text/html'});
  });
  await page.goto('http://bpt.test/index.html');
  await page.waitForFunction(() => window.__bpt);
  await page.evaluate(() => { for (let i = 0; i < 1200; i++) window.__step(50); });   // 60 s warm-up
  const SHOTS = [
    ['cage', [-8, -1, 7], [-2.4, 5.2, .3]],
    ['troli', [-9, 2, 9], [-6.5, 7.6, .3]],
    ['booth_east', [6, 4, 10], [11, 11.5, 1.5]],
    ['blast_bare', [-5, 1, 8], [-9.6, 6.6, .4]],
    ['pas_lanes', [3, 4, 7], [-1.6, 8.2, .4]],
    ['dock', [10, -14, 9], [3, -5, .5]],
  ];
  for (const [name, c, t] of SHOTS) {
    await page.evaluate(([c, t]) => { const b = window.__bpt; b.camera.position.copy(b.W(...c)); b.controls.target.copy(b.W(...t)); }, [c, t]);
    for (let k = 0; k < 6; k++) await page.evaluate(() => window.__step(50));
    await page.screenshot({path: `${OUT}${PRE}_${name}.jpg`, type: 'jpeg', quality: 88});
  }
} finally { await browser.close(); }
