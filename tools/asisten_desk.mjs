// Asisten BPT end to end in real Desk on bpt.localhost:8001 (bench start must be running; costs a few Haiku calls).
// Logs in like `bench browse` (a session made with LoginManager.login_as, deleted at the end), then:
//   1. from a list page, a question about station 10 then "masuk ke station nya" opens BPT Live on station 10;
//   2. a report question shows the PDF/Excel/PowerPoint buttons and the PDF downloads through bpt.asisten.unduh.
// Screenshots land in out/.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync, readFileSync} from 'fs';

const BENCH = process.env.HOME + '/Desktop/bpt-bench', SITE = 'http://bpt.localhost:8001', USER = process.env.USER_UJI || 'Administrator';
const OUT = new URL('out/', import.meta.url).pathname;
const py = code => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site="bpt.localhost", sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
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

  // 1. camera, Jesse's conversation of 2026-10-16: a data question about station 10, then "masuk ke station nya"
  await tanya(page, 'Sudah berapa tabung yang lewat stasiun 10 hari ini?');
  const jawab = await tanya(page, 'masuk ke station nya');
  await page.waitForURL(/\/desk\/bpt-live/, {timeout: 20000}).catch(() => {});
  check(/bpt-live/.test(page.url()), 'the answer opened BPT Live: ' + page.url() + ' | ' + jawab.slice(0, 120));
  const panel = await page.waitForFunction(() => {
    const t = document.querySelector('.bpt-live-host')?.shadowRoot?.getElementById('panel')?.innerText || '';
    return /STASIUN 10/i.test(t) && t;
  }, null, {timeout: 30000}).then(h => h.jsonValue()).catch(() => '');
  check(/Sandblast/i.test(panel), 'the twin flew to station 10 (Sandblast): ' + String(panel).slice(0, 80));
  check(!(await S(page, `return [...r.querySelectorAll('.msg.err')].map(e => e.textContent).join()`)), 'no error bubble in the panel');
  await page.waitForTimeout(1500);
  await page.screenshot({path: OUT + 'desk_twin_stasiun10.jpg', type: 'jpeg', quality: 85});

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
  check(!errs.length, 'no console errors: ' + errs.join(' | ').slice(0, 300));
} finally {
  await browser.close();
  py(`from frappe.sessions import delete_session\ndelete_session(${JSON.stringify(sid)}, reason="asisten_desk.mjs"); frappe.db.commit(); print("ok")`);
}
console.log(fails.length ? 'FAIL\n- ' + fails.join('\n- ') : 'asisten_desk ok');
process.exitCode = fails.length ? 1 : 0;
