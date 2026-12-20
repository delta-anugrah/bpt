// The roles in real Desk on bpt.localhost:8001 (bench start must be running; no API calls). Each demo user logs in like
// `bench browse` (a session made with LoginManager.login_as, deleted at the end) and opens BPT Live:
//   Pertamina: Indonesia with 8 MOR cards and no pins, MOR 1 shows PT Mebidangro Gas, its card dives into the twin,
//     Peta goes back out to Indonesia, MOR 3 into PT Sumedang Indah, Peta again, MOR 1 and the MBD pin into its twin;
//     stock and DOs are refused; never more than 2 WebGL canvases.
//   Pertamina MOR (mor3): only MOR 3 (its sample BPTs, every registered BPT with a location since 2026-12-09, Ciayu and BPT Petras Ujung Berung among them; no copy
//     of Ujung Berung's registered name, PT PATRA TRADING UJUNG BERUNG, beside it), no stock,
//     other MORs' twins refused;
//     the search into a copy, into Ciayu's own 22-station twin and into Ujung Berung's own 14-station twin.
//   Pemilik MBD: straight into its own BPT, no Peta button, one BPT from bpt.api.peta, Sumedang's twin refused.
//   Operator SMD: straight into Sumedang, its own 18-station twin.
//   Pemilik SMD and Pertamina against the paths the tenant leak hunt found (2026-10-20, bpt/peran.py `saring`): Frappe's
//     ignore_user_permissions and custom link queries, another company's report, ERPNext endpoints without a permission
//     check, prints and portal pages of another company's DO, doc methods, Tabung LPG.do_terakhir for Pertamina.
// Stills land in out/peta_desk_*.jpg.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.HOME + '/Desktop/bpt-bench', SITE = 'http://bpt.localhost:8001', OUT = new URL('out/', import.meta.url).pathname;
const SMD = 'PT Sumedang Indah', MBD = 'PT Mebidangro Gas', CMG = 'PT CIAYUMAJAKUNING GAS', UJB = 'BPT Petras Ujung Berung';
const UJB_DAFTAR = 'PT PATRA TRADING UJUNG BERUNG';  // its name on Pertamina's registered list (setup.SITUS `terdaftar`)
const py = code => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site="bpt.localhost", sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
// MOR 3's sample BPTs (setup.SITUS): Sumedang, Abel's three small ones, Ciayu (CMG), Ujung Berung and, since 2026-12-09,
// every other registered BPT with a location
const MOR3 = JSON.parse(py('import json\nfrom bpt import setup\nprint(json.dumps([s["pf"] for s in setup.SITUS if s["mor"] == 3 and s["jenis"] == "BPT"]))'));
const login = user => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
const exe = process.env.BPT_CHROME || undefined;  // unset: the Chromium build of the pinned playwright-core
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: exe, headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu']});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); }, sids = [];

// the page's state, read through the hosts' shadow roots: map cards, the twin's site header, the Peta pill, the clouds
const state = page => page.evaluate(() => {
  const hosts = [...document.querySelectorAll('.bpt-live-host')], vis = el => el && getComputedStyle(el).display !== 'none';
  const kartu = (map, jenis) => [...map.shadowRoot.querySelectorAll(`.kartu.${jenis}`)].filter(vis).map(k => k.querySelector('b.n').textContent);
  const map = hosts.find(h => h.shadowRoot?.querySelector('.cards')), ui = hosts.find(h => h.shadowRoot?.querySelector('.awan'));
  const twin = hosts.find(h => h.shadowRoot?.getElementById('siteId'));
  const peta = ui?.shadowRoot.querySelector('.peta');
  return {
    map: vis(map) ? {mor: kartu(map, 'mor'), bpt: [...map.shadowRoot.querySelectorAll('.pin')].filter(p => p.style.display !== 'none').map(p => p.querySelector('.nama').textContent)} : null,
    site: vis(twin) ? twin.shadowRoot.getElementById('siteId').textContent : null,
    peta: !!peta && !peta.hidden && getComputedStyle(peta).display !== 'none',
    clouds: !!ui?.shadowRoot.querySelector('.awan.tutup'),
    canvases: hosts.reduce((n, h) => n + (h.shadowRoot?.querySelectorAll('canvas').length || 0), 0),
  };
});
const until = (page, fn, what) => page.waitForFunction(fn, null, {timeout: 30000}).catch(() => fails.push('timed out: ' + what));
const settled = `(() => { const ui = [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.querySelector('.awan')); return ui && !ui.shadowRoot.querySelector('.awan.tutup'); })()`;
const api = (page, method, args = {}) => page.evaluate(([m, a]) => fetch(`/api/method/${m}?${new URLSearchParams(a)}`).then(r => r.status), [method, args]);
const apiJson = (page, method, args = {}) => page.evaluate(([m, a]) => fetch(`/api/method/${m}?${new URLSearchParams(a)}`).then(async r => ({status: r.status, message: (await r.json().catch(() => ({}))).message})), [method, args]);

async function open(user) {
  const sid = login(user);
  sids.push(sid);
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}});
  const page = await ctx.newPage();
  page.errs = [];
  page.on('pageerror', e => page.errs.push(e.message));
  page.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource|Unauthorized|403/.test(m.text()) && page.errs.push(m.text()));
  await page.goto(`${SITE}/app?sid=${sid}`);
  await page.goto(`${SITE}/desk/bpt-live`);
  return page;
}
const tapCard = (page, name) => page.evaluate(n => {   // a MOR card ("MOR 1") or a BPT's pin (its card shows on hover only)
  const map = [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.querySelector('.cards'));
  [...map.shadowRoot.querySelectorAll('.kartu.mor, .pin')].find(k => k.style.display !== 'none' && (k.querySelector('b.n') || k.querySelector('.nama')).textContent === n).click();
}, name);
// 'mor:MOR 1' waits for that MOR card (Indonesia), 'bpt:<name>' for that BPT's pin (inside its MOR)
const level = (page, want) => until(page, `(() => { const m = [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.querySelector('.cards'));
  const [sel, nama] = ${JSON.stringify(want.startsWith('bpt:') ? ['.pin', '.nama'] : ['.kartu.mor', 'b.n'])};
  return m && getComputedStyle(m).display !== 'none' && [...m.shadowRoot.querySelectorAll(sel)].some(k => k.style.display !== 'none' && k.querySelector(nama).textContent === ${JSON.stringify(want.split(':')[1])}); })()`, 'map level ' + want);

try {
  // Pertamina: Indonesia -> MOR 1 -> Mebidangro -> Peta -> Indonesia -> MOR 3 -> Sumedang
  let page = await open('pertamina@contoh.test');
  await level(page, 'mor:MOR 1');
  await until(page, settled, 'clouds open on Indonesia');
  await page.waitForTimeout(2500);
  let s = await state(page);
  check(s.map?.mor.length === 8 && !s.map.bpt.length && !s.site && !s.peta, 'Pertamina opens on Indonesia with 8 MOR cards: ' + JSON.stringify(s));
  check(await page.evaluate(() => { const b = [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.querySelector('.kembali'))?.shadowRoot.querySelector('.kembali'); return !!b && getComputedStyle(b).display !== 'none'; }), 'Kembali, its own button, on the map');
  await page.screenshot({path: OUT + 'peta_desk_indonesia.jpg', type: 'jpeg', quality: 85});
  const pins = await page.evaluate(() => [...[...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.querySelector('.cards')).shadowRoot.querySelectorAll('.pin')]
    .filter(p => p.style.display !== 'none').map(p => p.querySelector('b').textContent).sort().join());
  check(!pins, 'no pins on the Indonesia map (~600 BPTs would bury it): ' + pins);
  await tapCard(page, 'MOR 1');
  await level(page, `bpt:${MBD}`);
  await page.waitForTimeout(2500);
  s = await state(page);
  check(s.map?.bpt.includes(MBD), 'MOR 1 shows Mebidangro (beside its other sample BPTs): ' + JSON.stringify(s));
  await page.screenshot({path: OUT + 'peta_desk_mor1.jpg', type: 'jpeg', quality: 85});
  await tapCard(page, MBD);
  await until(page, `(() => { const t = [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.getElementById('siteId')); return t && t.shadowRoot.getElementById('siteId').textContent.includes(${JSON.stringify(MBD)}); })()`, 'MBD twin');
  await until(page, settled, 'clouds part over MBD');
  await page.waitForTimeout(2500);
  s = await state(page);
  check(s.site?.includes(MBD) && !s.map && s.peta && s.canvases <= 2, 'a card dives into Mebidangro: ' + JSON.stringify(s));
  check(await page.evaluate(() => !document.querySelector('.bpt-live-host').shadowRoot?.getElementById('back') && !![...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.querySelector('.kembali'))?.shadowRoot.querySelector('.kembali')), 'on a twin: Kembali is its own button, the twin keeps no ← of its own');
  await page.screenshot({path: OUT + 'peta_desk_mbd.jpg', type: 'jpeg', quality: 85});
  await page.evaluate(() => [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.querySelector('.peta')).shadowRoot.querySelector('.peta').click());
  await level(page, 'mor:MOR 3');                          // Peta lands at the BPT's MOR and pulls back out to Indonesia
  await until(page, settled, 'clouds part over the map');
  await page.waitForTimeout(2500);
  s = await state(page);
  check(s.map?.mor.length === 8 && !s.site && s.canvases <= 2, 'Peta goes back out to Indonesia: ' + JSON.stringify(s));
  await tapCard(page, 'MOR 3');
  await level(page, `bpt:${SMD}`);
  await page.waitForTimeout(1500);
  await tapCard(page, SMD);
  await until(page, `(() => { const t = [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.getElementById('siteId')); return t && getComputedStyle(t).display !== 'none' && t.shadowRoot.getElementById('siteId').textContent.includes(${JSON.stringify(SMD)}); })()`, 'SMD twin');
  await until(page, settled, 'clouds part over SMD');
  s = await state(page);
  check(s.site?.includes(SMD) && s.canvases <= 2, 'then MOR 3 into Sumedang: ' + JSON.stringify(s));
  // Peta, MOR 1, then the MBD pin into its twin
  await page.evaluate(() => [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.querySelector('.peta')).shadowRoot.querySelector('.peta').click());
  await level(page, 'mor:MOR 1');
  await until(page, settled, 'clouds part over Indonesia again');
  await page.waitForTimeout(2500);
  await tapCard(page, 'MOR 1');
  await level(page, `bpt:${MBD}`);
  await page.waitForTimeout(2000);
  await page.evaluate(() => [...[...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.querySelector('.cards')).shadowRoot.querySelectorAll('.pin')]
    .find(p => p.querySelector('b').textContent === 'MBD').click());
  await until(page, `(() => { const t = [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.getElementById('siteId')); return t && getComputedStyle(t).display !== 'none' && t.shadowRoot.getElementById('siteId').textContent.includes(${JSON.stringify(MBD)}); })()`, 'MBD twin from its pin');
  await until(page, settled, 'clouds part over MBD (pin)');
  s = await state(page);
  check(s.site?.includes(MBD) && s.canvases <= 2, 'the MBD pin inside MOR 1 dives into its twin: ' + JSON.stringify(s));
  check(await api(page, 'frappe.client.get_list', {doctype: 'Stock Entry'}) === 403 && await api(page, 'frappe.client.get_list', {doctype: 'Delivery Note'}) === 403,
    'Pertamina is refused stock and DOs');
  check(await api(page, 'bpt.api.twin_snapshot', {plant_floor: MBD}) === 200, 'Pertamina reads every twin');
  check(!page.errs.length, 'no console errors (Pertamina): ' + page.errs.join(' | ').slice(0, 300));
  await page.context().close();

  // Pertamina MOR 3: its MOR's map (its sample BPTs, since 2026-12-09 every registered BPT with a location; map copies
  // only for one not seeded yet), no way out to Indonesia; the server serves only MOR 3's; no stock, other MORs refused
  page = await open('mor3@contoh.test');
  await level(page, `bpt:${SMD}`);
  await until(page, settled, 'clouds open on MOR 3');
  await page.waitForTimeout(2000);
  s = await state(page);
  const pm = await apiJson(page, 'bpt.api.peta');
  check(!s.site && !s.map?.mor.length && MOR3.every(b => s.map?.bpt.includes(b)) && s.map.bpt.length > 80 && pm.message?.mor === 3
    && pm.message.sites.map(x => x.name).sort().join() === [...MOR3].sort().join()
    && MOR3.every(b => s.map.bpt.filter(n => n.toUpperCase() === b.toUpperCase()).length === 1)
    && !s.map.bpt.some(n => n.toUpperCase() === UJB_DAFTAR) && !pm.message.terdaftar.some(t => t.nama.toUpperCase() === UJB_DAFTAR)
    && pm.message.terdaftar.filter(t => t.nama === UJB).length === 1,
    'mor3: its MOR 3 map, its sample BPTs (no copy beside any, none under its registered name); the server serves only those: ' + JSON.stringify([s.map?.bpt.length, s.site, pm.message?.mor]));
  await page.screenshot({path: OUT + 'peta_desk_mor3.jpg', type: 'jpeg', quality: 85});
  // the header's search into a registered BPT (a map copy before 2026-12-09, a sample BPT since): the default
  // (19-station) twin under its own name, no station links for mor3 (no station screens)
  const cari = page.locator('.cari input');
  await cari.fill('kuwera'); await page.waitForTimeout(300);
  await cari.press('Enter');
  await until(page, `(() => { const t = [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.getElementById('siteId')); return t && getComputedStyle(t).display !== 'none' && t.shadowRoot.getElementById('siteId').textContent.includes('PT KUWERA PANDU KARYA'); })()`, 'a copy\'s twin from the search');
  await until(page, settled, 'clouds part over the copy');
  await page.waitForTimeout(2000);
  s = await state(page);
  const salinan = await page.evaluate(() => { const r = [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.getElementById('siteId')).shadowRoot;
    return {tab: r.getElementById('tabSt')?.textContent, links: r.querySelectorAll('[data-open^="Workstation"]').length}; });   // its retests may link (mor3 reads them); its stations may not
  check(s.site?.includes('PT KUWERA PANDU KARYA') && /19/.test(salinan.tab) && !salinan.links && s.canvases <= 2,
    'the search dives into a registered BPT: 19 stations, no station links: ' + JSON.stringify([s, salinan]));
  await page.screenshot({path: OUT + 'peta_desk_salinan.jpg', type: 'jpeg', quality: 85});
  // Ciayu's own twin (CMG, tools/bpt_live_cym.html, Jesse 2026-11-03): 22 stations named by its records, the annealing furnace at 16
  // counting that day's R4 (the station panel's Diproses hari ini is per_station)
  await page.evaluate(() => bpt.live.twin.perintah({aksi: 'mor', mor: 3}));   // back to the map, where the search is
  await level(page, `bpt:${CMG}`);
  await until(page, settled, 'clouds open on MOR 3 again');
  await cari.fill('ciayumajakuning'); await page.waitForTimeout(300);
  await cari.press('Enter');
  await until(page, `(() => { const t = [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.getElementById('siteId')); return t && getComputedStyle(t).display !== 'none' && t.shadowRoot.getElementById('siteId').textContent.includes(${JSON.stringify(CMG)}); })()`, 'Ciayu\'s twin from the search');
  await until(page, settled, 'clouds part over Ciayu');
  await page.waitForTimeout(2000);
  const pc = await page.evaluate(() => Object.fromEntries([...[...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.getElementById('siteId')).shadowRoot.querySelectorAll('.pin')]
    .map(p => [p.querySelector('.n')?.textContent, p.querySelector('.t')?.textContent.split(' · ')[0]]).filter(([n]) => /^\d+$/.test(n))));
  check(Object.keys(pc).length === 22 && pc[6] === 'Pembersih Seal Tape' && pc[9] === 'Functional Test' && pc[16] === 'Annealing' && pc[18] === 'Sablon' && pc[22]?.startsWith('Penimbangan Akhir'),
    "mor3: Ciayu's own 22 stations, by its records: " + JSON.stringify(pc));
  const r4 = +py(`print(frappe.db.sql("select count(*) from \`tabRetest Tabung\` where plant_floor=%s and kelas='R4' and status='Lulus' and tanggal=(select max(tanggal) from \`tabRetest Tabung\` where plant_floor=%s)", (${JSON.stringify(CMG)},) * 2)[0][0])`);
  const sc = await apiJson(page, 'bpt.api.twin_snapshot', {plant_floor: CMG});
  check(r4 > 0 && sc.message?.per_station?.[16] === r4, `mor3: Ciayu's furnace counts the day's R4 (${r4}): ` + JSON.stringify(sc.message?.per_station));
  await page.screenshot({path: OUT + 'peta_desk_cym.jpg', type: 'jpeg', quality: 85});
  // Ujung Berung's own twin (tools/bpt_live_ujb.html, from its official site plan, Jesse 2026-11-17): its 14 stations
  // pinned by its records' names
  await page.evaluate(() => bpt.live.twin.perintah({aksi: 'mor', mor: 3}));
  await level(page, `bpt:${UJB}`);
  await until(page, settled, 'clouds open on MOR 3 for Ujung Berung');
  await cari.fill('ujung berung'); await page.waitForTimeout(300);
  await cari.press('Enter');
  await until(page, `(() => { const t = [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.getElementById('siteId')); return t && getComputedStyle(t).display !== 'none' && t.shadowRoot.getElementById('siteId').textContent.includes(${JSON.stringify(UJB)}); })()`, 'Ujung Berung\'s twin from the search');
  await until(page, settled, 'clouds part over Ujung Berung');
  await page.waitForTimeout(2000);
  const pu = await page.evaluate(() => Object.fromEntries([...[...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.getElementById('siteId')).shadowRoot.querySelectorAll('.pin')]
    .map(p => [p.querySelector('.n')?.textContent, p.querySelector('.t')?.textContent.split(' · ')[0]]).filter(([n]) => /^\d+$/.test(n))));
  const su = (await apiJson(page, 'bpt.api.twin_snapshot', {plant_floor: UJB})).message;
  check(su?.stations?.length === 14 && Object.keys(pu).length === 14 && su.stations.every(w => pu[w.no] === w.name) && pu[7] === 'Functional Test'
    && pu[11] === 'Stamping' && pu[12] === 'Paint Booth' && pu[14] === 'Leak Test Akhir',
    "mor3: Ujung Berung's own 14 stations, by its records: " + JSON.stringify([pu, su?.stations?.map(w => [w.no, w.name])]));
  await page.screenshot({path: OUT + 'peta_desk_ujb.jpg', type: 'jpeg', quality: 85});
  check(await api(page, 'bpt.api.twin_snapshot', {plant_floor: MBD}) === 403 && await api(page, 'frappe.client.get_list', {doctype: 'Stock Entry'}) === 403, 'mor3: another MOR and stock are refused');
  // the MOR leak hunt's paths (2026-10-20)
  check(await api(page, 'erpnext.stock.utils.get_latest_stock_qty', {item_code: 'TBG-3KG'}) === 403, 'mor3: ERPNext stock helpers are refused');
  const upMbd = await apiJson(page, 'frappe.core.doctype.user_permission.user_permission.get_user_permissions', {user: 'pemilik@mebidangro.test'});
  check(!JSON.stringify(upMbd.message || {}).includes('MBD'), "mor3: another user's scope stays hidden: " + JSON.stringify(upMbd).slice(0, 120));
  check(await api(page, 'frappe.desk.treeview.get_children', {doctype: 'Warehouse', parent: ''}) === 403, 'mor3: tree views are refused');
  check(await api(page, 'frappe.realtime.has_permission', {doctype: 'Retest Tabung'}) === 403, "mor3: no doctype-wide live updates (other BPTs' names)");
  const tb = py(`print(frappe.db.get_value("Tabung LPG", {"status": "Beredar", "bpt_terakhir": ${JSON.stringify(SMD)}}))`);
  check(await api(page, 'frappe.desk.form.linked_with.get_submitted_linked_docs', {doctype: 'Tabung LPG', name: tb}) === 403, 'mor3: the cancel-all tree is refused');
  const bootCo = await page.evaluate(() => (frappe.boot.docs || []).filter(d => d.doctype === ':Company').map(d => d.name));
  check(!bootCo.length, "mor3: boot lists no company: " + bootCo);
  check(!page.errs.length, 'no console errors (mor3): ' + page.errs.join(' | ').slice(0, 300));
  await page.context().close();

  // Pemilik of Mebidangro: straight into its own BPT
  page = await open('pemilik@mebidangro.test');
  await until(page, `(() => { const t = [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.getElementById('siteId')); return t && t.shadowRoot.getElementById('siteId').textContent.includes(${JSON.stringify(MBD)}); })()`, 'Pemilik MBD twin');
  await until(page, settled, 'clouds part for Pemilik');
  await page.waitForTimeout(2000);
  s = await state(page);
  check(s.site?.includes(MBD) && !s.map && !s.peta, 'Pemilik MBD lands on its BPT without a map: ' + JSON.stringify(s));
  const peta = await page.evaluate(() => fetch('/api/method/bpt.api.peta').then(r => r.json()));
  check(peta.message?.sites?.map(x => x.name).join() === MBD, 'bpt.api.peta lists only its BPT: ' + JSON.stringify(peta.message?.sites?.map(x => x.name)));
  check(await api(page, 'bpt.api.twin_snapshot', {plant_floor: SMD}) === 403, "Sumedang's twin is refused");
  check(!page.errs.length, 'no console errors (Pemilik): ' + page.errs.join(' | ').slice(0, 300));
  await page.screenshot({path: OUT + 'peta_desk_pemilik.jpg', type: 'jpeg', quality: 85});
  await page.context().close();

  // Operator of Sumedang
  page = await open('operator@sumedang.test');
  await until(page, `(() => { const t = [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.getElementById('siteId')); return t && t.shadowRoot.getElementById('siteId').textContent.includes(${JSON.stringify(SMD)}); })()`, 'Operator SMD twin');
  s = await state(page);
  check(s.site?.includes(SMD) && !s.peta, 'Operator SMD lands on Sumedang: ' + JSON.stringify(s));
  // Sumedang's own twin, its 18 stations (2026-10-29) matched to its records by kunci: number -> pin label
  const ps = await page.evaluate(() => Object.fromEntries([...[...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.getElementById('siteId')).shadowRoot.querySelectorAll('.pin')]
    .map(p => [p.querySelector('.n')?.textContent, p.querySelector('.t')?.textContent.split(' · ')[0]]).filter(([n]) => /^\d+$/.test(n))));   // without a stopped station's status
  check(Object.keys(ps).length === 18 && ps[7] === 'Stamping' && ps[11] === 'Sandblast' && ps[12] === 'Tebal Plat' && ps[15] === 'Pasang Katup',
    "Operator SMD: Sumedang's 18 stations, by its records: " + JSON.stringify(ps));
  check(await api(page, 'bpt.api.twin_snapshot', {plant_floor: MBD}) === 403, "Mebidangro's twin is refused");
  // one BPT, so no Peta: Kembali (its own button, top-left) is the way out, to the Desk home (opened directly: no previous page)
  const tombol = await page.evaluate(() => { const b = [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.querySelector('.kembali'))?.shadowRoot.querySelector('.kembali'); return b ? {title: b.title, shown: getComputedStyle(b).display !== 'none'} : null; });
  check(tombol?.title === 'Kembali' && tombol.shown && !s.peta, 'a single-BPT user gets Kembali, not Peta: ' + JSON.stringify(tombol));
  await page.evaluate(() => [...document.querySelectorAll('.bpt-live-host')].find(h => h.shadowRoot?.querySelector('.kembali'))?.shadowRoot.querySelector('.kembali').click());
  await page.waitForURL(u => new URL(u).pathname === '/desk', {timeout: 10000}).catch(() => {});
  check(new URL(page.url()).pathname === '/desk', 'Kembali goes to the Desk home: ' + page.url());
  await page.context().close();

  // Pemilik SMD against the leak hunt's paths
  const dnMBD = JSON.parse(py(`import json; print(json.dumps(frappe.get_all("Delivery Note", filters={"company": ${JSON.stringify(MBD)}}, pluck="name")))`));
  page = await open('pemilik@sumedang.test');
  await page.waitForFunction(() => window.frappe?.csrf_token, null, {timeout: 30000});
  const rv = await apiJson(page, 'frappe.desk.reportview.get', {doctype: 'Retest Tabung', fields: '["name"]', filters: JSON.stringify([['plant_floor', '=', MBD]]), ignore_user_permissions: 1});
  check(rv.status === 200 && !(rv.message?.values || []).length, 'reportview ignores ignore_user_permissions: ' + JSON.stringify(rv).slice(0, 120));
  const sl = await apiJson(page, 'frappe.desk.search.search_link', {doctype: 'Delivery Note', txt: '', reference_doctype: 'Delivery Note', link_fieldname: 'amended_from', ignore_user_permissions: 1, page_length: 50});
  check(!(sl.message || []).some(x => dnMBD.includes(x.value)), 'link search ignores ignore_user_permissions: ' + JSON.stringify(sl).slice(0, 160));
  const sw = await apiJson(page, 'frappe.desk.search.search_widget', {doctype: 'Bin', txt: '', query: 'erpnext.controllers.queries.get_filtered_child_rows', filters: JSON.stringify({warehouse: 'Gudang BPT - MBD'})});
  check(sw.status !== 200 || !(sw.message || []).length, 'custom link queries are not run: ' + JSON.stringify(sw).slice(0, 160));
  check(await api(page, 'frappe.desk.query_report.run', {report_name: 'Stock Projected Qty', filters: JSON.stringify({company: MBD})}) === 403, "another company's Stock Projected Qty is refused");
  check(await api(page, 'frappe.desk.query_report.run', {report_name: 'Stock Ledger', filters: JSON.stringify({company: MBD, from_date: '2026-01-01', to_date: '2026-12-31'})}) === 403, "another company's Stock Ledger is refused");
  for (const extra of [{}, {user: 'Administrator'}]) {
    const r = await apiJson(page, 'frappe.desk.query_report.run', {report_name: 'Stock Projected Qty', filters: '{}', ...extra});
    const wh = [...new Set((r.message?.result || []).map(x => x.warehouse).filter(Boolean))];
    check(r.status === 200 && wh.join() === 'Gudang BPT - SMD', 'Stock Projected Qty holds to its own company ' + JSON.stringify(extra) + ': ' + wh);
  }
  const da = await apiJson(page, 'frappe.desk.query_report.run', {report_name: 'Downtime Analysis', filters: JSON.stringify({from_date: '2000-01-01', to_date: '2100-01-01'})});
  check(da.status === 200 && (da.message?.chart?.data?.labels || []).every(l => l.startsWith('SMD-')), 'Downtime Analysis chart shows only its own stations: ' + JSON.stringify(da.message?.chart?.data?.labels));
  // Laporan (both packages): its own BPT only, asked with no filter and with another BPT's
  for (const rep of ['Rekap Harian', 'Status Stasiun']) {
    const own = await apiJson(page, 'frappe.desk.query_report.run', {report_name: rep, filters: JSON.stringify({from_date: '2000-01-01', to_date: '2100-01-01'})});
    const lain = await apiJson(page, 'frappe.desk.query_report.run', {report_name: rep, filters: JSON.stringify({from_date: '2000-01-01', to_date: '2100-01-01', plant_floor: MBD})});
    const bpt = [...new Set((own.message?.result || []).map(x => x.plant_floor).filter(Boolean))];
    check(own.status === 200 && (own.message?.result || []).length && bpt.every(b => b === 'PT Sumedang Indah'), rep + ' shows only its own BPT: ' + bpt);
    check(lain.status !== 200 || !(lain.message?.result || []).length, rep + " shows nothing of another BPT: " + JSON.stringify(lain).slice(0, 160));
  }
  const ss = await apiJson(page, 'erpnext.manufacturing.doctype.plant_floor.plant_floor.get_stock_summary', {warehouse: 'Gudang BPT - MBD'});
  check(ss.status === 200 && !(ss.message || []).length, "another BPT's stock summary comes back empty: " + JSON.stringify(ss).slice(0, 120));
  check(await api(page, 'erpnext.stock.get_item_details.get_bin_details', {item_code: 'TBG-3KG', warehouse: 'Gudang BPT - MBD'}) === 403, "another BPT's bin is refused");
  check(await api(page, 'erpnext.manufacturing.doctype.workstation.workstation.get_workstations', {plant_floor: MBD}) === 403, "another BPT's stations are refused");
  const halaman = u => page.evaluate(u => fetch(u).then(r => r.status), u);
  check([403, 404].includes(await halaman(`/printview?doctype=Delivery%20Note&name=${dnMBD[0]}`)), "another company's DO print is refused");
  check([403, 404].includes(await halaman(`/shipments/${dnMBD[0]}`)), 'ERPNext portal pages are refused');  // blokir answers 404 since 2026-10-21
  const rdm = await page.evaluate(() => fetch('/api/method/run_doc_method', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': frappe.csrf_token},
    body: JSON.stringify({dt: 'Plant Floor', dn: 'PT Sumedang Indah', method: 'make_stock_entry'})}).then(r => r.status));
  check(rdm === 403, 'doc methods are refused to read-only users: ' + rdm);
  check(!page.errs.length, 'no console errors (Pemilik SMD): ' + page.errs.join(' | ').slice(0, 300));
  await page.context().close();

  // Pertamina: no stock, no DO numbers
  page = await open('pertamina@contoh.test');
  await page.waitForFunction(() => window.frappe?.csrf_token, null, {timeout: 30000});
  const ssP = await apiJson(page, 'erpnext.manufacturing.doctype.plant_floor.plant_floor.get_stock_summary', {warehouse: 'Gudang BPT - SMD'});
  check(ssP.status === 200 && !(ssP.message || []).length, 'Pertamina: the stock summary comes back empty: ' + JSON.stringify(ssP).slice(0, 120));
  const beredar = py(`print(frappe.db.get_value("Tabung LPG", {"status": "Beredar"}))`);
  const gd = await apiJson(page, 'frappe.desk.form.load.getdoc', {doctype: 'Tabung LPG', name: beredar});
  check(gd.status === 200 && !('do_terakhir' in ((await page.evaluate(n => fetch(`/api/method/frappe.desk.form.load.getdoc?doctype=Tabung%20LPG&name=${n}`).then(r => r.json()), beredar)).docs?.[0] || {})),
    'Pertamina: a cylinder opens without its DO number');
  await page.context().close();
} finally {
  await browser.close();
  py(`from frappe.sessions import delete_session\nfor sid in ${JSON.stringify(sids)}:\n    delete_session(sid, reason="peta_desk.mjs")\nfrappe.db.commit(); print("ok")`);
}
console.log(fails.length ? 'FAIL\n- ' + fails.join('\n- ') : 'peta_desk ok');
process.exitCode = fails.length ? 1 : 0;
