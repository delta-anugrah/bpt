// CCTV Gate (bpt/cctv.py, page cctv-gate) in real Desk on a mode sumber dev site (env CRAWL_SITE, default
// cloud2.localhost) served on CRAWL_PORT (default 8037, e.g. `bench serve --port 8037`). Needs site config
// `bpt_cctv_url` (a relay address nothing listens on, e.g. http://127.0.0.1:18888) and `bpt_cctv_kamera`
// {"UJBS": ["gate"]}, and an SPBE Plant Floor. Accounts: `bpt.cctv._uji_akun` makes a System Manager and an SPBE User
// (and the gate row UJBS when missing), `_uji_hapus` removes them at the end, also on failure; sign-in is a bench
// session (no OTP, `frappe.flags.bpt_sesi_bench`). As the System Manager: the page lists UJBS, picking it shows
// "Menghubungkan..." then "Kamera tidak terjangkau" with "Coba lagi" (no relay); a failing list (a faked 500) shows the
// error line with "Coba lagi", which loads it again. As the SPBE User: /desk/cctv-gate is not
// found (sent back to /desk). Fails on any dialog, JS error or HTTP 4xx/5xx. Last line `cctv_desk: lulus`.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'cloud2.localhost', PORT = process.env.CRAWL_PORT || '8037';
const py = (site, code) => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(site)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = (site, user) => py(site, `from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True  # the bench's own session: no OTP on the cloud (replikasi/akun.py)
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
const SM = 'cek-cctv-desk-sm@contoh.test', SPBE = 'cek-cctv-desk-spbe@contoh.test';
mkdirSync(OUT, {recursive: true});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); }, sids = [];
let browser;

const JAGA = `(() => { if (window.__dialog) return; window.__dialog = [];
  for (const n of ['msgprint', 'throw']) { const o = frappe[n]; frappe[n] = function (...a) { window.__dialog.push(String(a[0]?.message || a[0] || '')); return o.apply(this, a); }; } })()`;

async function open(user, path, sebelum) {
  const sid = login(SITE, user);
  sids.push(sid);
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}});
  const page = await ctx.newPage();
  if (sebelum) await sebelum(page);
  page.errs = [];
  page.on('pageerror', e => page.errs.push('js: ' + e.message));
  // the relay is down on purpose: its refused connection is the state under test
  page.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource|Unauthorized|ERR_CONNECTION_REFUSED/.test(m.text()) && page.errs.push('console: ' + m.text()));
  // not this page's: a bench whose apps/frappe is another bench's (its dist hashes differ from this bench's assets.json),
  // and the Asisten's "Halo Perta" list, refused on a site without the voice's key (suara._jaga)
  const LAIN = /socket\.io|\/assets\/(frappe|erpnext)\/dist\/.*\.css$|\/api\/method\/bpt\.halo\.daftar$/;
  page.on('response', r => r.status() >= 400 && !(r.status() < 500 && LAIN.test(r.url())) && !/socket\.io/.test(r.url()) && page.errs.push(`http ${r.status()} ${r.url()}`));
  const base = `http://${SITE}:${PORT}`;
  await page.goto(`${base}/app?sid=${sid}`);
  await page.goto(base + path);
  await page.waitForFunction(() => window.frappe?.csrf_token && window.frappe?.boot, null, {timeout: 30000});
  await page.evaluate(JAGA);
  return page;
}
const tutup = async (page, siapa) => {
  const dialog = await page.evaluate(() => window.__dialog || []);
  check(!dialog.length, `${siapa}: a dialog: ${dialog.join(' | ').slice(0, 200)}`);
  // and one shown before JAGA was installed (the list call can beat it)
  check(!(await page.$('.modal.show')), `${siapa}: a dialog on screen`);
  check(!page.errs.length, `${siapa}: ${page.errs.join(' | ').slice(0, 400)}`);
  await page.context().close();
};

try {
  check(py(SITE, 'from bpt import cctv\nprint(cctv._uji_akun())') === 'ok', '_uji_akun failed');
  browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true, args: ['--use-angle=metal']});

  // a viewer: the list, then the states without a relay
  let page = await open(SM, '/desk/cctv-gate');
  await page.waitForSelector('.bpt-cctv .c-spbe option[value="UJBS"]', {state: 'attached', timeout: 30000});
  check((await page.textContent('.bpt-cctv .c-status')) === 'Pilih SPBE', 'viewer: no "Pilih SPBE" before a pick');
  await page.evaluate(() => {
    const el = document.querySelector('.bpt-cctv .c-status');
    window.__status = [];
    new MutationObserver(() => window.__status.push(el.textContent)).observe(el, {childList: true, characterData: true, subtree: true});
  });
  await page.selectOption('.bpt-cctv .c-spbe', 'UJBS');
  await page.waitForFunction(() => document.querySelector('.bpt-cctv .c-status')?.textContent === 'Kamera tidak terjangkau', null, {timeout: 25000})
    .catch(() => fails.push('viewer: never "Kamera tidak terjangkau"'));
  const urutan = await page.evaluate(() => window.__status);
  const i = urutan.indexOf('Menghubungkan...'), j = urutan.indexOf('Kamera tidak terjangkau');
  check(i >= 0 && j > i, `viewer: states ${JSON.stringify(urutan)}`);
  check(await page.isVisible('.bpt-cctv .c-ulang'), 'viewer: no "Coba lagi"');
  await page.screenshot({path: OUT + 'cctv_viewer.jpg', type: 'jpeg', quality: 85});
  await tutup(page, 'viewer');

  // the list fails (server answers 500): the error line with "Coba lagi", never "no camera"; the retry loads it
  let gagalDaftar = true;
  page = await open(SM, '/desk/cctv-gate', p => p.route(/bpt\.cctv\.daftar/, r => gagalDaftar ? r.fulfill({status: 500, body: '{}', contentType: 'application/json'}) : r.continue()));
  await page.waitForSelector('.bpt-cctv .c-ulang', {state: 'visible', timeout: 30000}).catch(() => fails.push('list error: no "Coba lagi"'));
  const st = await page.textContent('.bpt-cctv .c-status');
  check(st === 'Kamera tidak terjangkau', 'list error: status ' + JSON.stringify(st));
  gagalDaftar = false;
  await page.click('.bpt-cctv .c-ulang');
  await page.waitForSelector('.bpt-cctv .c-spbe option[value="UJBS"]', {state: 'attached', timeout: 15000}).catch(() => fails.push('list error: the retry did not load the list'));
  page.errs = page.errs.filter(e => !/http 500 .*bpt\.cctv\.daftar/.test(e));  // the 500 this case made
  await tutup(page, 'list error');

  // an SPBE operator: the route is not found (sent home), nothing of the page drawn
  page = await open(SPBE, '/desk/cctv-gate');
  await page.waitForTimeout(3000);
  check(!/cctv-gate/.test(page.url()), 'spbe user: still on ' + page.url());
  check(!(await page.$('.bpt-cctv')), 'spbe user: the page was drawn');
  check(!(await page.evaluate(() => !!frappe.boot.page_info?.['cctv-gate'])), 'spbe user: cctv-gate in page_info');
  await page.screenshot({path: OUT + 'cctv_spbe.jpg', type: 'jpeg', quality: 85});
  await tutup(page, 'spbe user');
} catch (e) { fails.push('crash: ' + (e.stack || e)); }
finally {
  for (const sid of sids) py(SITE, `frappe.db.delete("Sessions", {"sid": ${JSON.stringify(sid)}}); frappe.db.commit()`);
  try { py(SITE, 'from bpt import cctv\nprint(cctv._uji_hapus())'); } catch (e) { fails.push('_uji_hapus: ' + e.message); }
  if (browser) await browser.close();
}
if (fails.length) { console.log(fails.join('\n')); console.log('cctv_desk: GAGAL'); process.exit(1); }
console.log('cctv_desk: lulus');
