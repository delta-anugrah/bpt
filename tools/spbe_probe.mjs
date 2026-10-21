// Headless probe of the SPBE twin (MotionClone/spbe-live): run N simulated minutes on a fake clock, report errors, flow, queues,
// rejects, spacing, conservation and truck collisions, test picking, then write stills to out/spbe_<shot>.jpg.
// Usage: node spbe_probe.mjs [minutes=10]
import {chromium} from 'playwright-core';
import {mkdirSync, readFileSync} from 'fs';

const MIN = +(process.argv[2] || 10), DIR = process.env.HOME + '/Desktop/MotionClone/spbe-live/', OUT = new URL('out/', import.meta.url).pathname;
const EXE = process.env.HOME + '/Library/Caches/ms-playwright/chromium-1228/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing';
const HOOK = '\nwindow.__dbg = {THREE, scene, camera, controls, spbe, ST, PATHS, SC, B, GAP, YARD, select};\n';
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: EXE, headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu']});
try {
  const page = await browser.newPage({viewport: {width: 1600, height: 900}});
  const errs = [];
  page.on('pageerror', e => errs.push('pageerror: ' + e.message));
  page.on('console', m => { if (['error', 'warning', 'assert'].includes(m.type())) errs.push(m.type() + ': ' + m.text()); });
  await page.addInitScript(() => { let t = 0; const q = []; performance.now = () => t; window.requestAnimationFrame = cb => q.push(cb); window.__step = ms => { t += ms; q.splice(0).forEach(cb => cb(t)); }; });
  await page.route('http://spbe.test/**', route => {
    const f = new URL(route.request().url()).pathname.slice(1) || 'index.html';
    if (f !== 'index.html') return route.fulfill({path: DIR + f});
    const h = readFileSync(DIR + f, 'utf8'), i = h.lastIndexOf('</script>');
    return route.fulfill({body: h.slice(0, i) + HOOK + h.slice(i), contentType: 'text/html'});
  });
  await page.goto('http://spbe.test/index.html');
  await page.waitForFunction(() => window.__dbg, null, {timeout: 20000});

  const res = await page.evaluate(MIN => {
    const {THREE, spbe, ST, PATHS, SC, GAP, YARD} = window.__dbg;
    // obstacles a truck may not touch: anything in the plant standing on the yard (deck, columns, stairs, bumpers, tank saddles)
    const boxes = [], b3 = new THREE.Box3();
    const inside = (o, root) => { for (let p = o; p; p = p.parent) if (p === root) return true; return false; };
    spbe.group.updateMatrixWorld(true);
    spbe.group.traverse(o => {
      if (!o.isMesh || o.isInstancedMesh || spbe.trucks.some(t => inside(o, t.g))) return;
      const bb = b3.setFromObject(o);
      if (bb.min.y < -.05 && bb.max.y > YARD + .05 && bb.min.y < YARD + 3) boxes.push({x0: bb.min.x, x1: bb.max.x, z0: bb.min.z, z1: bb.max.z, y: +bb.max.y.toFixed(2)});
    });
    const obbVsBox = (A, b) => {                                  // 2D SAT, returns penetration depth (0 = clear)
      const bx = (b.x0 + b.x1) / 2, bz = (b.z0 + b.z1) / 2, ex = (b.x1 - b.x0) / 2, ez = (b.z1 - b.z0) / 2;
      let pen = Infinity;
      for (const [ax, az] of [[1, 0], [0, 1], [A.ux, A.uz], [-A.uz, A.ux]]) {
        const ro = A.hu * Math.abs(A.ux * ax + A.uz * az) + A.hv * Math.abs(-A.uz * ax + A.ux * az), rb = ex * Math.abs(ax) + ez * Math.abs(az);
        const o = ro + rb - Math.abs((bx - A.cx) * ax + (bz - A.cz) * az); if (o <= 0) return 0; pen = Math.min(pen, o);
      }
      return pen;
    };
    const obbOverlap = (A, Bb) => {
      let pen = Infinity;
      for (const [ax, az] of [[A.ux, A.uz], [-A.uz, A.ux], [Bb.ux, Bb.uz], [-Bb.uz, Bb.ux]]) {
        const r = O => O.hu * Math.abs(O.ux * ax + O.uz * az) + O.hv * Math.abs(-O.uz * ax + O.ux * az);
        const o = r(A) + r(Bb) - Math.abs((Bb.cx - A.cx) * ax + (Bb.cz - A.cz) * az); if (o <= 0) return 0; pen = Math.min(pen, o);
      }
      return pen;
    };
    const truckObb = t => { const y = t.g.rotation.y, ux = Math.cos(y), uz = -Math.sin(y), lc = (4.34 - 2.75) / 2; return {cx: t.g.position.x + ux * lc, cz: t.g.position.z + uz * lc, ux, uz, hu: (4.34 + 2.75) / 2, hv: 1.175}; };
    const st = {trucks: {frames: 0, max: 0}, hits: {}, spacing: {frames: 0, min: 9}, overlap: {frames: 0, minD: 9}, maxQ: {}, stuck: {}, conserve: 0, util: 0, perMin: [], trips: [0, 0]};
    const last = new Map(); let t = 0, done0 = spbe.doneLive, n = 0;
    const r0 = {a2: spbe.afkir2Live, kor: spbe.korLive, a6: spbe.afkir6Live, re: spbe.recheckN};
    for (let f = 0; f < MIN * 60 * 20; f++) {
      window.__step(50); t += .05;
      if (f % 20) continue;                                   // sample once per simulated second
      n++;
      const vis = spbe.trucks.filter(x => x.g.visible);
      if (vis.length === 2) { const d = obbOverlap(truckObb(vis[0]), truckObb(vis[1])); if (d > 0) { st.trucks.frames++; st.trucks.max = Math.max(st.trucks.max, d); } }
      for (const tr of vis) for (const b of boxes) { const d = obbVsBox(truckObb(tr), b); if (d > .02) { const k = (tr.out ? 'muat' : 'bongkar') + ':' + tr.st; const e = st.hits[k] ||= {n: 0, max: 0}; e.n++; e.max = Math.max(e.max, +d.toFixed(2)); e.box = [b.x0, b.x1, -b.z1, -b.z0].map(v => +v.toFixed(2)); } }
      // spacing along each path, and drawn positions of everything on the belts
      let bad = false;
      for (const pn of Object.keys(PATHS)) {
        const on = spbe.cyl.filter(c => c.s === 'move' && c.route[c.leg].p === pn).sort((a, b) => a.d - b.d);
        for (let i = 1; i < on.length; i++) { const g = on[i].d - on[i - 1].d; st.spacing.min = Math.min(st.spacing.min, g); if (g < GAP - .02) bad = true; }
      }
      if (bad) st.spacing.frames++;
      const mv = spbe.cyl.filter(c => c.s === 'move');
      let minD = 9; for (let i = 0; i < mv.length; i++) for (let j = i + 1; j < mv.length; j++) { const d = mv[i].pos.distanceTo(mv[j].pos); if (d < minD) minD = d; }
      if (minD < .42) st.overlap.frames++; st.overlap.minD = Math.min(st.overlap.minD, minD);
      for (let k = 1; k < ST.length; k++) st.maxQ[k] = Math.max(st.maxQ[k] || 0, spbe.stationState(k).queue);
      st.util += SC.filter(s => s.st === 'fill').length / 12;
      for (const c of spbe.cyl) {
        if (!['move', 'fill', 'kor'].includes(c.s)) continue;
        const k = c.s + (c.s === 'move' ? c.route[c.leg].p : ''), pos = c.pos.x.toFixed(2) + ',' + c.pos.z.toFixed(2), L = last.get(c);
        if (!L || L.pos !== pos) last.set(c, {pos, since: t}); else if (t - L.since > 180) st.stuck[k] = Math.max(st.stuck[k] || 0, Math.round(t - L.since));
      }
      if (spbe.start + spbe.intakeN - spbe.doneLive - spbe.scrapN !== spbe.cyl.length) st.conserve++;
      if (f % 1200 === 0 && f) st.perMin.push(spbe.doneLive - done0), done0 = spbe.doneLive;
    }
    st.util = +(st.util / n).toFixed(2); st.trips = spbe.trucks.map(x => x.trips || 0);
    st.rejects = {pas1: spbe.afkir2Live - r0.a2, koreksi: spbe.korLive - r0.kor, bocor: spbe.afkir6Live - r0.a6, recheck: spbe.recheckN - r0.re};
    st.totals = {intake: spbe.intakeN, loaded: spbe.doneLive, onSite: spbe.cyl.length, filled: spbe.filled, tepat: +spbe.tepatRate.toFixed(1), afkir: spbe.afkir};
    st.boxes = boxes.length;
    return st;
  }, MIN);
  // picking through the real raycast path: a cylinder on a pan, a scale cabinet, a truck
  const pick = await page.evaluate(() => {
    const {THREE, spbe, camera, SC} = window.__dbg, ray = new THREE.Raycaster(), out = {};
    const aim = (p, from) => { camera.position.copy(p).add(from); camera.lookAt(p); camera.updateMatrixWorld(); camera.updateProjectionMatrix(); const v = p.clone().project(camera); ray.setFromCamera(new THREE.Vector2(v.x, v.y), camera); return ray.intersectObjects(spbe.pick, true)[0]; };
    const up = o => { while (o && o.userData.st === undefined && !o.userData.truck) o = o.parent; return o; };
    const c = spbe.cyl.find(x => x.s === 'fill');
    if (c) { const h = aim(c.rp.clone().setY(c.rp.y + .4), new THREE.Vector3(-3, 6, -5)); out.pan = h?.object === spbe.inst ? (spbe.slots[h.instanceId] === c ? 'ok' : 'other ' + spbe.slots[h.instanceId]?.s) : 'MISS ' + h?.object.type; }
    { const s = SC[5], h = aim(new THREE.Vector3(s.x, 1.2, 7.66), new THREE.Vector3(0, 4, -6)); out.scale = up(h?.object)?.userData.st === 3 ? 'ok' : 'MISS ' + up(h?.object)?.userData.st; }
    { const tr = spbe.trucks.find(x => x.g.visible); if (tr) { const h = aim(tr.g.position.clone().setY(1.5), new THREE.Vector3(-6, 8, -8)); out.truck = up(h?.object)?.userData.truck === tr ? 'ok' : 'MISS'; } }
    return out;
  });
  console.log(JSON.stringify({minutes: MIN, errors: errs.slice(0, 10), pick, ...res}, null, 1));
  // stills (plan coordinates: x east, y north, h up)
  const SHOTS = [
    ['home', [-29.5, -37.5, 32], [-1.5, .5, 0]],                // CENTER + SITE_OFF, the view the page opens on
    ['row', [-7, -1.5, 7], [-7, -6.6, .8]],
    ['pas1', [4, 1, 6], [-1.5, -2.6, .8]],
    ['pas2_koreksi', [-6, -2.5, 7], [-11.8, -4.4, .7]],
    ['bath_cap', [-8, -5.5, 6], [-9.2, -1.3, .6]],
    ['dock', [-6, 18, 10], [-7, 1, -.5]],
    ['plan', [-1, -.01, 56], [-1, 0, 0]],                         // camera a hair south of the target, so north is up
  ];
  await page.evaluate(() => window.__dbg.select(null));
  for (const [name, c, t] of SHOTS) {
    await page.evaluate(([c, t]) => { const b = window.__dbg; b.camera.position.copy(b.B(...c)); b.controls.target.copy(b.B(...t)); }, [c, t]);
    for (let k = 0; k < 6; k++) await page.evaluate(() => window.__step(50));
    await page.screenshot({path: `${OUT}spbe_${name}.jpg`, type: 'jpeg', quality: 88});
  }
} finally { await browser.close(); }
