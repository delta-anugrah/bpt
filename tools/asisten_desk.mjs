// Asisten BPT end to end in real Desk on bpt.localhost:8001 (bench start must be running; costs a few Haiku calls).
// Logs in like `bench browse` (a session made with LoginManager.login_as, deleted at the end), then:
//   1. from a list page, a question about station 11 of SMD then "masuk ke station nya" opens BPT Live on station 11;
//   2. a report question shows the PDF/Excel/PowerPoint buttons and the PDF downloads through bpt.asisten.unduh;
//   3. buka_halaman, one question per jenis: a filtered list (and, as Administrator, the stations of a BPT named in the
//      question), a report with its dates, a record's form, each landing with
//      its filters and no dialog; then (2+ BPTs) "tunjukkan MOR 3" opens BPT Live on the map.
// The list and report settings Desk saves for the user (their filters) are put back at the end. Screenshots land in out/.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync, readFileSync} from 'fs';

const BENCH = process.env.HOME + '/Desktop/bpt-bench', SITE = 'http://bpt.localhost:8001', USER = process.env.USER_UJI || 'Administrator';
const OUT = new URL('out/', import.meta.url).pathname;
const py = code => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site="bpt.localhost", sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
// Desk saves a list's or report's filters on the user: snapshot them (cache and table) to put back at the end
const KEYS = ['Retest Tabung', 'Downtime Analysis', 'Workstation'];
const snap = py(`import json; u=${JSON.stringify(USER)}
print(json.dumps({k: [frappe.safe_decode(frappe.cache.hget("_user_settings", f"{k}::{u}") or "") or None, (frappe.db.sql("select data from __UserSettings where user=%s and doctype=%s", (u, k)) or [[None]])[0][0]] for k in ${JSON.stringify(KEYS)}}))`);
const sid = py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.local.login_manager.login_as(${JSON.stringify(USER)}); frappe.db.commit(); print(frappe.session.sid)`);
const exe = process.env.HOME + '/Library/Caches/ms-playwright/chromium-1228/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing';
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: exe, headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu']});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); };
const S = (page, js) => page.evaluate(`(() => { const r = document.getElementById('bpt-asisten')?.shadowRoot; ${js} })()`);
async function tanya(page, q) {
  const n = await S(page, `return r.querySelectorAll('.msg.b').length`);
  await page.locator('#bpt-asisten').locator('#q').fill(q);
  await page.keyboard.press('Enter');
  await page.waitForFunction(n => document.getElementById('bpt-asisten').shadowRoot.querySelectorAll('.msg.b').length > n
    && !document.getElementById('bpt-asisten').shadowRoot.getElementById('kirim').disabled, n, {timeout: 120000});
  return S(page, `return [...r.querySelectorAll('.msg.b')].at(-1).innerText`);
}
try {
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}, acceptDownloads: true});
  const page = await ctx.newPage();
  const errs = [];
  page.on('pageerror', e => errs.push(e.message));
  page.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource|Unauthorized/.test(m.text()) && errs.push(m.text()));
  await page.goto(`${SITE}/app?sid=${sid}`);
  await page.goto(`${SITE}/desk/retest-tabung`);
  await page.waitForSelector('#bpt-asisten', {state: 'attached', timeout: 30000});
  await page.locator('#bpt-asisten').locator('#fab').click();

  // 1. camera, Jesse's conversation of 2026-10-16: a data question about a station, then "masuk ke station nya". He asked about
  // station 10, then SMD's Sandblast; since SMD's 18 stations (2026-10-29) the Sandblast is station 11
  await tanya(page, 'Sudah berapa tabung yang lewat stasiun 11 di PT Sumedang Indah hari ini?');  // named: Administrator sees every BPT
  const jawab = await tanya(page, 'masuk ke station nya');
  await page.waitForURL(/\/desk\/bpt-live/, {timeout: 20000}).catch(() => {});
  check(/bpt-live/.test(page.url()), 'the answer opened BPT Live: ' + page.url() + ' | ' + jawab.slice(0, 120));
  const panel = await page.waitForFunction(() => {
    const t = document.querySelector('.bpt-live-host')?.shadowRoot?.getElementById('panel')?.innerText || '';
    return /STASIUN 11/i.test(t) && t;
  }, null, {timeout: 30000}).then(h => h.jsonValue()).catch(() => '');
  check(/Sandblast/i.test(panel), 'the twin flew to station 11 (Sandblast): ' + String(panel).slice(0, 80));
  check(!(await S(page, `return [...r.querySelectorAll('.msg.err')].map(e => e.textContent).join()`)), 'no error bubble in the panel');
  await page.waitForTimeout(1500);
  await page.screenshot({path: OUT + 'desk_twin_stasiun11.jpg', type: 'jpeg', quality: 85});

  // 2. a report and a real PDF download through bpt.asisten.unduh
  await tanya(page, 'Buatkan laporan jumlah retest per status hari ini sebagai grafik pai.');
  const tombol = await S(page, `return [...[...r.querySelectorAll('.msg.b')].at(-1).querySelectorAll('.acts button')].map(b => b.textContent)`);
  check(tombol.join() === 'Salin,Excel,PDF,PowerPoint', 'report buttons: ' + tombol);
  await page.screenshot({path: OUT + 'desk_laporan.jpg', type: 'jpeg', quality: 85});
  if (tombol.includes('PDF')) {
    const [dl] = await Promise.all([
      page.waitForEvent('download', {timeout: 60000}),
      S(page, `[...[...r.querySelectorAll('.msg.b')].at(-1).querySelectorAll('.acts button')].find(b => b.textContent === 'PDF').click()`),
    ]);
    const file = await dl.path();
    check(readFileSync(file).subarray(0, 4).toString() === '%PDF' && /\.pdf$/.test(dl.suggestedFilename()), 'PDF downloaded: ' + dl.suggestedFilename());
  }

  // 3. buka_halaman: each jenis lands with its filters applied and no dialog (frappe.msgprint is counted; a shown .modal is
  // position:fixed, so its offsetParent is null: rendered boxes count instead)
  await page.evaluate(() => { window.__dialog = []; const m = frappe.msgprint; frappe.msgprint = function (x, ...a) { __dialog.push(String(x?.message || x).slice(0, 120)); return m.call(this, x, ...a); }; });
  const dialog = () => page.evaluate(() => [...__dialog, ...[...document.querySelectorAll('.modal.show')].filter(m => m.getClientRects().length && getComputedStyle(m).display !== 'none').map(m => m.innerText.slice(0, 80))]);
  const tunggu = (fn, arg) => page.waitForFunction(fn, arg, {timeout: 30000}).then(h => h.jsonValue()).catch(() => null);
  await tanya(page, 'Buka daftar retest yang afkir karena bocor.');
  const daftar = await tunggu(() => {
    const f = window.cur_list?.doctype === 'Retest Tabung' && frappe.get_route()[0] === 'List' && cur_list.filter_area?.get() || [];
    return f.some(x => x[1] === 'alasan_afkir' && x[3] === 'Bocor') && JSON.stringify(f);
  });
  check(daftar, 'daftar: the Retest Tabung list opened filtered on Bocor: ' + page.url());
  await page.waitForTimeout(1500);
  await page.screenshot({path: OUT + 'desk_buka_daftar.jpg', type: 'jpeg', quality: 85});
  if (USER === 'Administrator') {  // a BPT named by name: the review saw plant_floor=GKS land as an empty list
    await tanya(page, 'Buka daftar stasiun PT Gerbangkertosusila Gas.');
    const ws = await tunggu(() => {
      const f = window.cur_list?.doctype === 'Workstation' && frappe.get_route()[0] === 'List' && cur_list.filter_area?.get() || [];
      return f.some(x => x[1] === 'plant_floor' && x[3] === 'PT Gerbangkertosusila Gas') && cur_list.data?.length > 0 && JSON.stringify(f);
    });
    check(ws, 'daftar: the Workstation list opened on PT Gerbangkertosusila Gas, not empty: ' + page.url());
  }
  await tanya(page, 'Tampilkan laporan Downtime Analysis untuk 10 sampai 16 Oktober 2026.');
  const lap = await tunggu(() => {
    const v = frappe.get_route()[1] === 'Downtime Analysis' && frappe.query_report?.report_name === 'Downtime Analysis'
      && frappe.query_report.filters?.length && frappe.query_report.get_filter_values();  // filters exist once the report loaded
    return v && String(v.from_date).startsWith('2026-10-10') && String(v.to_date).startsWith('2026-10-16') && JSON.stringify(v);
  });
  check(lap, 'laporan: Downtime Analysis opened on 10-16 Oct 2026: ' + page.url());
  await page.waitForTimeout(1500);
  await page.screenshot({path: OUT + 'desk_buka_laporan.jpg', type: 'jpeg', quality: 85});
  await tanya(page, 'Buka retest tabung yang paling baru.');
  const dok = await tunggu(() => window.cur_frm?.doctype === 'Retest Tabung' && frappe.get_route()[0] === 'Form' && cur_frm.docname);
  check(dok, 'dokumen: a Retest Tabung form opened: ' + page.url());
  await page.waitForTimeout(1000);
  await page.screenshot({path: OUT + 'desk_buka_dokumen.jpg', type: 'jpeg', quality: 85});
  const d = await dialog();
  check(!d.length, 'no dialog after buka_halaman: ' + d.join(' | '));
  if (await page.evaluate(() => frappe.xcall('bpt.api.peta', {}, 'GET').then(r => (r.sites || []).length >= 2))) {
    await tanya(page, 'Tunjukkan MOR 3.');
    await page.waitForURL(/\/desk\/bpt-live/, {timeout: 20000}).catch(() => {});
    check(/bpt-live/.test(page.url()), 'MOR 3: BPT Live opened for the map: ' + page.url());
    await page.waitForTimeout(4000);
    await page.screenshot({path: OUT + 'desk_peta_mor3.jpg', type: 'jpeg', quality: 85});
  }
  check(!(await S(page, `return [...r.querySelectorAll('.msg.err')].map(e => e.textContent).join()`)), 'no error bubble after the moves');
  console.log('daftar', daftar, '| laporan', lap, '| dokumen', dok);
  check(!errs.length, 'no console errors: ' + errs.join(' | ').slice(0, 300));
} finally {
  await browser.close();
  py(`import json; from frappe.sessions import delete_session
u=${JSON.stringify(USER)}
for k, (c, d) in json.loads(${JSON.stringify(snap)}).items():
    frappe.cache.hdel("_user_settings", f"{k}::{u}") if c is None else frappe.cache.hset("_user_settings", f"{k}::{u}", c)
    frappe.db.sql("delete from __UserSettings where user=%s and doctype=%s", (u, k))
    if d is not None: frappe.db.sql("insert into __UserSettings (user, doctype, data) values (%s, %s, %s)", (u, k, d))
delete_session(${JSON.stringify(sid)}, reason="asisten_desk.mjs"); frappe.db.commit(); print("ok")`);
}
console.log(fails.length ? 'FAIL\n- ' + fails.join('\n- ') : 'asisten_desk ok');
process.exitCode = fails.length ? 1 : 0;
