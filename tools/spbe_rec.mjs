// Deterministic capture of the SPBE Live twin (MotionClone/spbe-live) for the ~30 s voiceover film, the SPBE twin of rec.mjs:
// fake clock, clean 3D (no dashboard), one screenshot per frame, black-on-glow subtitle.
// `node spbe_rec.mjs` -> out/spbe_frames/0000.jpg…; `node spbe_rec.mjs 3 10.5 20` -> out/spbe_still_<t>.jpg only. Then, with the take:
//   ffmpeg -y -framerate 30 -i out/spbe_frames/%04d.jpg -i <take.mp3> -map 0:v -map 1:a -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p \
//     -c:a aac -b:a 192k -af apad -t <DUR> -movflags +faststart ~/Desktop/MotionClone/spbe-live/spbe-sumedang-vo.mp4
// (no take yet: drop the -i <take>, -map 1:a, -c:a, -af -> silent spbe-sumedang-30s.mp4)
import {chromium} from 'playwright-core';
import {mkdirSync, readFileSync, rmSync} from 'fs';

const SRC = process.env.HOME + '/Desktop/MotionClone/spbe-live/', OUT = new URL('out/', import.meta.url).pathname, FR = OUT + 'spbe_frames/', FPS = 30;
const STILLS = process.argv.slice(2).map(Number);
const exe = process.env.HOME + '/Library/Caches/ms-playwright/chromium-1228/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing';
const HOOK = '\nwindow.__spbe = {camera, controls, W: (x, y, h = 0) => B(x, y, h)};\n';

const browser = await chromium.launch({executablePath: exe, headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu']});
const page = await browser.newPage({viewport: {width: 1920, height: 1080}, deviceScaleFactor: 1});
page.on('pageerror', e => console.error('PAGE', e.message));
await page.addInitScript(() => {
  let t = 0; const q = [];
  performance.now = () => t;
  window.requestAnimationFrame = cb => q.push(cb);
  window.__step = ms => { t += ms; q.splice(0).forEach(cb => cb(t)); };
});
await page.route('http://spbe.test/**', route => {
  const f = new URL(route.request().url()).pathname.slice(1) || 'index.html';
  if (f !== 'index.html') return route.fulfill({path: SRC + f});
  const h = readFileSync(SRC + f, 'utf8').replace("name: 'PT Sumedang Indah'", "name: 'SPBE Chunur Company'"), i = h.lastIndexOf('</script>');
  return route.fulfill({body: h.slice(0, i) + HOOK + h.slice(i), contentType: 'text/html'});
});
await page.goto('http://spbe.test/index.html');
await page.waitForFunction(() => window.__spbe);

// shots: [start s, end s, camFrom [x,y,h], camTo, tgtFrom, tgtTo] in plan coords (x east, y north, h up; trucks north, scales south)
const SHOTS = [   // cut in the take's sentence pauses
  [0, 6.5, [-30, -38, 32], [-17, -22, 19], [-1.5, .5, 0], [-3, 0, 0]],              // the whole site
  [6.5, 11.45, [9, 9, 7], [7, 3, 6], [-1.5, 1, 0], [-1.6, -3, .5]],                  // bongkar truck -> chain -> PERTA PAS 1
  [11.45, 15.15, [-2, -13, 9], [-10, -13, 9], [-3.5, -6.5, .7], [-10.5, -6.5, .7]],    // along the 12 filling scales
  [15.15, 19.25, [-21, -10, 7], [-19, -6, 6], [-12, -5, .7], [-11.5, -4, .7]],        // PERTA PAS 2, koreksi
  [19.25, 22.5, [-11, -7, 6], [-6, -8, 8], [-10.3, -1.3, .7], [-7, 1, .5]],         // water bath, seal cap, roller into the muat truck
  [22.5, 27, [-8, -10, 10], [-20, -25, 22], [-7, 0, .5], [-3, 0, 0]],             // pull back to the whole site
];
const SUBS = [   // [start s, text]: phrase onsets from silencedetect on the take (11 pauses = 11 phrases)
  [0, 'Inilah SPBE, pengisian tabung LPG tiga kilo,'], [4.3, 'dipantau langsung dari satu layar.'],
  [6.7, 'Tabung kosong dibongkar dari truk, lalu ditimbang otomatis oleh PERTA PAS.'],
  [11.55, 'Dua belas timbangan mengisi tiga kilo gas di setiap tabung.'],
  [15.3, 'PERTA PAS menimbang ulang; isi yang kurang langsung dikoreksi.'],
  [19.4, 'Setiap tabung diuji bocor dan dipasang seal cap,'], [22.65, 'lalu dimuat ke truk, kembali ke agen.'],
];
const DUR = 27, subAt = t => SUBS.findLast(x => t >= x[0])[1];
const shotAt = t => SHOTS.find(s => t < s[1]) || SHOTS.at(-1);

await page.evaluate(() => {   // clean 3D: hide the dashboard (as twin_capture.py CLEAN); lower-third caption as rec.mjs
  const st = document.createElement('style');
  st.textContent = 'header.top,.kpis,.tools,#panel,.tbl,#pins,.toast{display:none!important}';
  document.head.appendChild(st);
  const c = document.createElement('div'); c.id = 'cap';
  c.style.cssText = 'position:fixed;left:50%;bottom:56px;transform:translateX(-50%);width:980px;text-align:center;color:#0b0f19;font:700 36px/1.25 Inter,system-ui,sans-serif;letter-spacing:-.3px;z-index:99;text-shadow:0 0 6px #fff,0 0 12px #fff,0 0 2px #fff';
  document.body.appendChild(c);
});
const setFrame = (t, s) => page.evaluate(([t, s, cap]) => {
  const b = window.__spbe, [t0, t1, c0, c1, g0, g1] = s, k = Math.min(1, Math.max(0, (t - t0) / (t1 - t0)));
  const e = k < .5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2, L = (a, z) => a.map((v, i) => v + (z[i] - v) * e);
  const [cx, cy, ch] = L(c0, c1), [gx, gy, gh] = L(g0, g1);
  b.camera.position.copy(b.W(cx, cy, ch)); b.controls.target.copy(b.W(gx, gy, gh));
  document.getElementById('cap').textContent = cap;
}, [t, s, subAt(t)]);

const warm = 40;   // seconds of sim before frame 0 so the line and the trucks are running
for (let i = 0; i < warm * FPS; i += 3) await page.evaluate(() => window.__step(100));

mkdirSync(OUT, {recursive: true});
const N = Math.round(DUR * FPS), last = STILLS.length ? Math.round(Math.max(...STILLS) * FPS) : N - 1;
if (!STILLS.length) { rmSync(FR, {recursive: true, force: true}); mkdirSync(FR); }
let t0 = Date.now();
for (let i = 0; i <= last; i++) {
  const t = i / FPS;
  await setFrame(t, shotAt(t));
  await page.evaluate(() => window.__step(1000 / 30));
  if (!STILLS.length) await page.screenshot({path: FR + String(i).padStart(4, '0') + '.jpg', type: 'jpeg', quality: 92});
  else for (const s of STILLS) if (Math.round(s * FPS) === i) await page.screenshot({path: OUT + `spbe_still_${s}.jpg`, type: 'jpeg', quality: 90});
  if (i % 90 === 0) console.log(`frame ${i}/${N} ${((Date.now() - t0) / 1000).toFixed(0)}s`);
}
await browser.close();
