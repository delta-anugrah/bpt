// Deterministic capture of the standalone BPT Live for the 43 s voiceover film: fake clock, one screenshot per frame.
// `node rec.mjs` -> out/frames/0000.jpg…; `node rec.mjs 12.5` -> out/still_12.5.jpg only. Then, with the ElevenLabs take:
//   ffmpeg -y -framerate 30 -i out/frames/%04d.jpg -i ~/Downloads/'ElevenLabs_2026-10-14T14_52_13_Olish - Professional, Friendly and Clear_pvc_sp100_s50_sb75_v4.mp3' \
//     -map 0:v -map 1:a -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -af apad -t 43 -movflags +faststart ~/Desktop/MotionClone/bpt-live/bpt-sumedang-vo.mp4
import {chromium} from 'playwright-core';
import {mkdirSync, readFileSync, rmSync} from 'fs';

const SRC = process.env.HOME + '/Desktop/MotionClone/bpt-live/', OUT = new URL('out/', import.meta.url).pathname, FR = OUT + 'frames/', FPS = 30;
const ONLY = process.argv[2] ? +process.argv[2] : null;
const exe = process.env.HOME + '/Library/Caches/ms-playwright/chromium-1228/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing';
// the live demo, plus a hook at the end of its module for the camera and the side panel
const HOOK = '\nwindow.__bpt = {camera, controls, V, W: (x, y, z = 0) => B(x, y, z), center: () => CENTER.clone(), pick: s => { sel = s; refreshUI(true); }};\n';

const browser = await chromium.launch({executablePath: exe, headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu']});
const page = await browser.newPage({viewport: {width: 1920, height: 1080}, deviceScaleFactor: 1});
page.on('pageerror', e => console.error('PAGE', e.message));
await page.addInitScript(() => {
  let t = 0; const q = [];
  performance.now = () => t;
  window.requestAnimationFrame = cb => q.push(cb);
  window.__step = ms => { t += ms; q.splice(0).forEach(cb => cb(t)); };
});
await page.route('http://bpt.test/**', route => {
  const f = new URL(route.request().url()).pathname.slice(1) || 'index.html';
  if (f !== 'index.html') return route.fulfill({path: SRC + f});
  const h = readFileSync(SRC + f, 'utf8'), i = h.lastIndexOf('</script>');
  return route.fulfill({body: h.slice(0, i) + HOOK + h.slice(i), contentType: 'text/html'});
});
await page.goto('http://bpt.test/index.html');
await page.waitForFunction(() => window.__bpt);

// shots: [start s, end s, camFrom [x,y,h], camTo, tgtFrom, tgtTo, caption] in plan coords (x east, y north, h up)
const SHOTS = [   // cut on the voiceover's paragraph breaks
  [0, 7.5, [-44, -54, 56], [-27, -35, 34], [4, 3, 0], [3, 3.5, 0]],
  [7.5, 14.6, [1, 3.5, 58], [1.2, 4.5, 48], [1, 4, 0], [1.2, 4.5, 0]],
  [14.6, 23.6, [-12, -12, 10], [-10, -3, 9], [-.4, -1.5, .8], [-1.2, 5, .8]],
  [23.6, 30.6, [-1, -5, 17], [1, -1, 16], [-9.5, 7.5, .5], [-11, 8, .5]],
  [30.6, 34.6, [-5, -1, 19], [9, 0, 19], [0, 10.5, 1], [6, 10.5, 1]],
  [34.6, 43, [-2, -15, 18], [-28, -38, 38], [3, -2, 1], [3, 3.5, 0]],
];
const SUBS = [   // [start s, text], start = first word in the ElevenLabs take
  [0, 'Inilah PT Sumedang Indah, bengkel pemeliharaan tabung LPG tiga kilo,'], [5.3, 'dipantau langsung dari satu layar.'],
  [7.68, 'Empat belas stasiun, satu lini lurus di tengah pabrik.'], [11.52, 'Setiap mesin melaporkan statusnya secara langsung.'],
  [14.62, 'Tabung dikosongkan, diuji bocor dan hidrostatik,'], [18.32, 'lalu ditimbang otomatis oleh PERTA PAS.'],
  [21.1, 'Yang gagal langsung masuk kandang afkir.'], [23.76, 'Tabung yang perlu plat dibawa troli ke gudang las.'],
  [26.44, 'Katupnya diuji dan diseal, lalu tabung disandblast.'], [30.74, 'Setelah itu, tabung naik ke konveyor gantung untuk dicat ulang.'],
  [34.72, 'Diuji bocor sekali lagi, dicek tebal cat,'], [38.0, 'ditimbang akhir, lalu kembali ke SPBE.'], [41.36, 'PERTA PAS.'],
];
const DUR = 43, subAt = t => SUBS.findLast(x => t >= x[0])[1];
const shotAt = t => SHOTS.find(s => t < s[1]) || SHOTS.at(-1);

await page.evaluate(() => {   // lower-third caption + DATA CONTOH tag
  const c = document.createElement('div'); c.id = 'cap';
  c.style.cssText = 'position:fixed;left:50%;bottom:56px;transform:translateX(-50%);width:980px;text-align:center;color:#0b0f19;font:700 36px/1.25 Inter,system-ui,sans-serif;letter-spacing:-.3px;z-index:99;text-shadow:0 0 6px #fff,0 0 12px #fff,0 0 2px #fff';
  document.body.appendChild(c);
});
const setFrame = (t, s) => page.evaluate(([t, s, cap]) => {
  const b = window.__bpt, [t0, t1, c0, c1, g0, g1] = s, k = Math.min(1, Math.max(0, (t - t0) / (t1 - t0)));
  const e = k < .5 ? 2 * k * k : 1 - (-2 * k + 2) ** 2 / 2, L = (a, z) => a.map((v, i) => v + (z[i] - v) * e);
  const [cx, cy, ch] = L(c0, c1), [gx, gy, gh] = L(g0, g1);
  b.camera.position.copy(b.W(cx, cy, ch)); b.controls.target.copy(b.W(gx, gy, gh));
  const el = document.getElementById('cap'); el.textContent = cap;
  // shot 3: open the PAS station panel mid-shot; shot 4: back to the site panel
  if (t0 === 14.6 && t > 18.3 && !window.__p5) { window.__p5 = 1; b.pick({type: 'station', k: 5}); }
  if (t0 === 23.6 && !window.__p0) { window.__p0 = 1; b.pick(null); }
}, [t, s, subAt(t)]);

const warm = 40;   // seconds of sim before frame 0 so the line is full
for (let i = 0; i < warm * FPS; i += 3) await page.evaluate(() => window.__step(100));

mkdirSync(OUT, {recursive: true});
const N = DUR * FPS;
let t0 = Date.now();
if (ONLY != null) {
  for (let i = 0; i < ONLY * FPS; i++) { await setFrame(i / FPS, shotAt(i / FPS)); await page.evaluate(() => window.__step(1000 / 30)); }
  await page.screenshot({path: OUT + `still_${ONLY}.jpg`, type: 'jpeg', quality: 90});
} else {
  rmSync(FR, {recursive: true, force: true}); mkdirSync(FR);
  for (let i = 0; i < N; i++) {
    const t = i / FPS;
    await setFrame(t, shotAt(t));
    await page.evaluate(() => window.__step(1000 / 30));
    await page.screenshot({path: FR + String(i).padStart(4, '0') + '.jpg', type: 'jpeg', quality: 92});
    if (i % 90 === 0) console.log(`frame ${i}/${N} ${((Date.now() - t0) / 1000).toFixed(0)}s`);
  }
}
await browser.close();
