// Headless probe of the BPT twin: run N simulated minutes with a fake clock and report errors, flow, queues, rejects and collisions.
// Usage: node probe.mjs [minutes=30] [file=~/Desktop/MotionClone/bpt-live/index.html]
import {chromium} from 'playwright-core';
import {readFileSync} from 'fs';
import {dirname} from 'path';

const MIN = +(process.argv[2] || 30), FILE = process.argv[3] || process.env.HOME + '/Desktop/MotionClone/bpt-live/index.html', DIR = dirname(FILE) + '/';
const EXE = process.env.HOME + '/Library/Caches/ms-playwright/chromium-1228/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing';
const browser = await chromium.launch({executablePath: EXE, headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu']});
try {
  const page = await browser.newPage({viewport: {width: 1280, height: 720}});
  const errs = [];
  page.on('pageerror', e => errs.push('pageerror: ' + e.message));
  page.on('console', m => { if (['error', 'warning', 'assert'].includes(m.type())) errs.push(m.type() + ': ' + m.text()); });
  await page.addInitScript(() => { let t = 0; const q = []; performance.now = () => t; window.requestAnimationFrame = cb => q.push(cb); window.__step = ms => { t += ms; q.splice(0).forEach(cb => cb(t)); }; });
  await page.route('http://bpt.test/**', route => {
    const f = new URL(route.request().url()).pathname.slice(1) || 'index.html';
    if (f !== 'index.html') return route.fulfill({path: DIR + f});
    let h = readFileSync(FILE, 'utf8'); const i = h.lastIndexOf('</script>');
    h = h.slice(0, i) + '\nwindow.__dbg = {THREE, scene, camera, bpt, ST, PATHS, WALK, PARK, CAGE, GD, select, get sel() { return sel; }, stationQ: k => bpt.stationState(k)};\n' + h.slice(i);
    return route.fulfill({body: h, contentType: 'text/html'});
  });
  await page.goto('http://bpt.test/index.html');
  await page.waitForFunction(() => window.__dbg);

  const res = await page.evaluate(async MIN => {
    const {THREE, bpt, ST, PATHS, WALK, CAGE} = window.__dbg;
    // ---- static obstacles (AABBs in plan x/z, with a height range) for the troli cart ----
    const boxes = [], b3 = new THREE.Box3(), m4 = new THREE.Matrix4();
    const inside = (o, root) => { for (let p = o; p; p = p.parent) if (p === root) return true; return false; };
    bpt.group.updateMatrixWorld(true);
    bpt.group.traverse(o => {
      if (!o.isMesh || o === bpt.inst || inside(o, bpt.porter.fig) || bpt.trucks.some(t => inside(o, t.g)) || bpt.sparks.includes(o)) return;
      const gt = o.geometry.type; if (gt === 'PlaneGeometry' || gt === 'RingGeometry' || gt === 'CircleGeometry') return;
      const add = bb => { if (bb.max.y > .03 && bb.min.y < 1.9) boxes.push({x0: bb.min.x, x1: bb.max.x, z0: bb.min.z, z1: bb.max.z, tag: o.isInstancedMesh ? 'conveyor' : (o.parent?.userData?.st !== undefined ? 'st' + o.parent.userData.st : 'shell')}); };
      if (o.isInstancedMesh) { o.geometry.computeBoundingBox(); for (let i = 0; i < o.count; i++) { o.getMatrixAt(i, m4); m4.premultiply(o.matrixWorld); add(o.geometry.boundingBox.clone().applyMatrix4(m4)); } }
      else add(b3.setFromObject(o).clone());
    });
    boxes.push({x0: CAGE.x - .95, x1: CAGE.x + .95, z0: CAGE.z - .95, z1: CAGE.z + .95, tag: 'cage'});
    // ---- helpers ----
    const obbVsBox = (cx, cz, ux, uz, hu, hv, b) => {           // 2D SAT, returns penetration depth (0 = clear)
      const vx = -uz, vz = ux, bx = (b.x0 + b.x1) / 2, bz = (b.z0 + b.z1) / 2, ex = (b.x1 - b.x0) / 2, ez = (b.z1 - b.z0) / 2, dx = bx - cx, dz = bz - cz;
      let pen = Infinity;
      for (const [ax, az] of [[1, 0], [0, 1], [ux, uz], [vx, vz]]) {
        const ro = hu * Math.abs(ux * ax + uz * az) + hv * Math.abs(vx * ax + vz * az), rb = ex * Math.abs(ax) + ez * Math.abs(az), d = Math.abs(dx * ax + dz * az);
        const o = ro + rb - d; if (o <= 0) return 0; pen = Math.min(pen, o);
      }
      return pen;
    };
    const obbOverlap = (A, Bb) => {                              // two OBBs {cx, cz, ux, uz, hu, hv}
      let pen = Infinity;
      for (const [ax, az] of [[A.ux, A.uz], [-A.uz, A.ux], [Bb.ux, Bb.uz], [-Bb.uz, Bb.ux]]) {
        const r = O => O.hu * Math.abs(O.ux * ax + O.uz * az) + O.hv * Math.abs(-O.uz * ax + O.ux * az);
        const o = r(A) + r(Bb) - Math.abs((Bb.cx - A.cx) * ax + (Bb.cz - A.cz) * az); if (o <= 0) return 0; pen = Math.min(pen, o);
      }
      return pen;
    };
    const truckObb = t => { const y = t.g.rotation.y, ux = Math.cos(y), uz = -Math.sin(y), lc = (4.34 - 2.75) / 2; return {cx: t.g.position.x + ux * lc, cz: t.g.position.z + uz * lc, ux, uz, hu: (4.34 + 2.75) / 2, hv: 1.175}; };
    // ---- run ----
    const st = {cart: {}, trucks: {frames: 0, max: 0}, overlap: {frames: 0, minD: 9}, held: 0, maxQ: {}, stuck: {}, rejects: [], t4: 0, perMin: [], samples: 0};
    const lanes0 = {...bpt.lanes}, last = new Map(); let t = 0, afk0 = bpt.afkir, done0 = bpt.doneLive;
    const FRAMES = MIN * 60 * 20;
    for (let f = 0; f < FRAMES; f++) {
      window.__step(50); t += .05;
      if (f % 20) continue;                                   // sample once per simulated second
      st.samples++;
      // troli cart vs obstacles
      const p = bpt.porter, ux = Math.cos(p.yaw), uz = -Math.sin(p.yaw);
      const cx = p.pos.x + ux * 1.07, cz = p.pos.z + uz * 1.07;
      let key = p.walk ? 'walk:' + Object.keys(WALK).find(k => WALK[k] === p.walk) + ':' + p.walk.seg(p.d) : 'park:' + p.st;
      let pen = 0, hit = '', hb = null;
      for (const b of boxes) { const d = obbVsBox(cx, cz, ux, uz, .725, .475, b); if (d > pen) { pen = d; hit = b.tag; hb = b; } }
      const e = st.cart[key] ||= {n: 0, hit: 0, max: 0, tags: {}};
      e.n++; if (pen > .02) { e.hit++; e.tags[hit] = (e.tags[hit] || 0) + 1; if (pen > e.max) { e.max = pen; e.worst = {porter: [+p.pos.x.toFixed(2), +(-p.pos.z).toFixed(2), +(p.yaw * 180 / Math.PI).toFixed(0)], box: [+hb.x0.toFixed(2), +hb.x1.toFixed(2), +(-hb.z1).toFixed(2), +(-hb.z0).toFixed(2)]}; } }
      // trucks
      const [ta, tb] = bpt.trucks;
      if (ta.g.visible && tb.g.visible) { const d = obbOverlap(truckObb(ta), truckObb(tb)); if (d > 0) { st.trucks.frames++; st.trucks.max = Math.max(st.trucks.max, d); } }
      // moving floor cylinders closer than one diameter
      const mv = bpt.cyl.filter(c => c.s === 'move' && !(c.route[c.leg].p === 'C' && c.pos.y > 1));
      let minD = 9; for (let i = 0; i < mv.length; i++) for (let j = i + 1; j < mv.length; j++) { const d = Math.hypot(mv[i].pos.x - mv[j].pos.x, mv[i].pos.z - mv[j].pos.z); if (d < minD) minD = d; }
      if (minD < .42) st.overlap.frames++; st.overlap.minD = Math.min(st.overlap.minD, minD);
      // stations
      if (bpt.stationState(5).held) st.held++;
      for (let k = 1; k < ST.length; k++) { const q = bpt.stationState(k).queue; st.maxQ[k] = Math.max(st.maxQ[k] || 0, q); }
      // stuck: moving cylinders whose drawn position has not changed for > 180 s (excluding lane ends waiting for the troli)
      for (const c of bpt.cyl) {
        const k = c.s + (c.s === 'move' ? c.route[c.leg].p : ''), pos = c.pos.x.toFixed(2) + ',' + c.pos.z.toFixed(2), L = last.get(c);
        if (!L || L.pos !== pos) last.set(c, {pos, since: t}); else if (t - L.since > 180) st.stuck[k] = Math.max(st.stuck[k] || 0, Math.round(t - L.since));
      }
      if (bpt.afkir > afk0) { st.rejects.push(Math.round(t)); afk0 = bpt.afkir; }
      if (f % 1200 === 0 && f) st.perMin.push(bpt.doneLive - done0), done0 = bpt.doneLive;
    }
    st.t4 = bpt.lanes.T4 - lanes0.T4; st.lanesLive = Object.fromEntries(Object.keys(lanes0).map(k => [k, bpt.lanes[k] - lanes0[k]]));
    st.shipped = bpt.doneLive; st.alive = bpt.cyl.length;
    st.consistent = {pas: bpt.processed(5) === Object.values(bpt.lanes).reduce((a, b) => a + b), afkir: bpt.afkir === bpt.hydroAfkir + bpt.lanes.AFKIR};
    st.boxes = boxes.length;
    return st;
  }, MIN);
  // picking: aim at a gudang cylinder and raycast through the real canvas click path
  const pick = await page.evaluate(() => {
    const {THREE, bpt, camera, select} = window.__dbg;
    const c = bpt.cyl.find(x => x.s === 'gudang') || bpt.cyl.find(x => x.s === 'bstage') || bpt.cyl.find(x => x.s === 'stage');
    if (!c) return 'no parked cylinder to test';
    camera.position.set(c.rp.x - 6, 8, c.rp.z + 6); camera.lookAt(c.rp); camera.updateMatrixWorld(); camera.updateProjectionMatrix();
    const ndc = c.rp.clone().setY(c.rp.y + .3).project(camera), ray = new THREE.Raycaster(); ray.setFromCamera(new THREE.Vector2(ndc.x, ndc.y), camera);
    const hit = ray.intersectObjects(bpt.pick, true)[0];
    return hit && hit.object === bpt.inst ? `hit ${bpt.slots[hit.instanceId]?.id} (${bpt.slots[hit.instanceId]?.s}) aiming at ${c.id} (${c.s})` : 'MISS ' + (hit ? hit.object.type : 'nothing');
  });
  console.log(JSON.stringify({minutes: MIN, errors: errs.slice(0, 10), pick, ...res}, null, 1));
} finally { await browser.close(); }
