// The Developer menu in real Desk (Abel 2026-11-19), on a mode tunggal site with seed_demo's users. Env CRAWL_SITE
// (default bpt.localhost) and BPT_PORT (default 8001: `bench start`'s web) name it. Each user signs in like
// `bench browse` (a session deleted at the end), as kendaraan_desk.mjs does.
//   Administrator: boot has the Developer icon and its sidebar in tunggal's order (Kamera, Demo, Perusahaan (Paket),
//     Perangkat; no Bengkel page, no Replikasi); the BPT sidebar no Company, the System sidebar no demo switches;
//     /desk/setelan-kamera shows the status box and both buttons, Tes kirim ke grup answers an alert (never a dialog);
//     a value typed and saved reaches the server (then put back blank); every Developer link opens with no dialog.
//   Pemilik SMD: no Developer icon or sidebar; bpt.baca_manual.status answers 403.
// Fails on any dialog, JS error or HTTP 4xx/5xx (but the owner's refused call). Stills to out/developer_*.jpg. Last
// line `developer_desk: lulus`.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'bpt.localhost', PORT = process.env.BPT_PORT || '8001';
const py = code => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(SITE)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = user => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true, args: ['--use-angle=metal']});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); }, sids = [];
const JAGA = `(() => { if (window.__dialog) return; window.__dialog = [];
  for (const n of ['msgprint', 'throw']) { const o = frappe[n]; frappe[n] = function (...a) {
    const t = String(a[0]?.message || a[0] || '');
    if (!a[0]?.alert && !/"alert":\s*1/.test(t)) window.__dialog.push(t);  // alert: 1 is the save toast, not a dialog
    return o.apply(this, a); }; } })()`;
const base = `http://${SITE}:${PORT}`;

async function open(user, path, {izin4xx = false} = {}) {
  const sid = login(user);
  sids.push(sid);
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}});
  const page = await ctx.newPage();
  page.setDefaultNavigationTimeout(Number(process.env.DEVELOPER_NAV_MS) || 60000);
  page.errs = [];
  page.on('pageerror', e => page.errs.push('js: ' + e.message));
  page.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource|Unauthorized|403|404/.test(m.text()) && page.errs.push('console: ' + m.text()));
  page.on('response', r => r.status() >= 400 && !(izin4xx && r.status() < 500) && !/socket\.io|\/icons\/desktop_icons\//.test(r.url()) && page.errs.push(`http ${r.status()} ${r.url()}`));
  await page.goto(`${base}/app?sid=${sid}`);
  await pergi(page, path);
  return page;
}
async function pergi(page, path) {
  await page.goto(base + path);
  await page.waitForFunction(() => window.frappe?.csrf_token && window.frappe?.boot, null, {timeout: 60000});
  await page.evaluate(JAGA);
  await page.waitForTimeout(1500);
}
const dialog = async (page, siapa) => {
  const d = await page.evaluate(() => window.__dialog.splice(0));
  check(!d.length, `${siapa}: a dialog: ${d.join(' | ').slice(0, 200)}`);
  check(!page.errs.length, `${siapa}: ${page.errs.splice(0).join(' | ').slice(0, 400)}`);
};
const SB = (page, key) => page.evaluate(k => {
  const sb = (frappe.boot.workspace_sidebar_item || {})[k];
  return sb ? (sb.items || []).map(i => i.link_to || i.label) : null;
}, key);

try {
  // Administrator, mode tunggal
  let page = await open('Administrator', '/desk/setelan-kamera');
  check(await page.evaluate(() => (frappe.boot.desktop_icons || []).some(i => i.label === 'Developer')), 'Administrator: no Developer icon');
  const dev = await SB(page, 'developer');
  check(JSON.stringify(dev) === JSON.stringify(['Kamera', 'Setelan Kamera', 'Baca Kamera', 'Demo', 'Retest Demo', 'SPBE Demo',
    'Bengkel', 'Company', 'Perangkat', 'Perangkat Lokasi']), 'Developer sidebar in tunggal: ' + JSON.stringify(dev));
  check(!(await SB(page, 'bpt') || []).includes('Company'), 'the BPT sidebar still has Perusahaan (Paket)');
  const sistem = await SB(page, 'system') || [];
  check(!sistem.includes('Retest Demo') && !sistem.includes('SPBE Demo'), 'the System sidebar still has the demo switches');
  await page.waitForFunction(() => /Fitur:/.test(document.querySelector('[data-fieldname="status_html"]')?.textContent || ''), null, {timeout: 15000})
    .catch(() => fails.push('Setelan Kamera: no status box'));
  const kotak = await page.textContent('[data-fieldname="status_html"]').catch(() => '');
  check(/make api-key/.test(kotak), 'the status box does not point to make api-key: ' + kotak.slice(0, 200));
  for (const label of ['Tes kirim ke grup', 'Pasang webhook']) {
    check(await page.locator(`button:has-text("${label}")`).count() > 0, `no ${label} button`);
  }
  await page.screenshot({path: OUT + 'developer_setelan.jpg', quality: 70});
  // a configured site would really post to the team's group: click only where Telegram is not set up
  if (py('from bpt import baca_manual\nprint(baca_manual.terpasang())') === 'False') {
    await page.locator('button:has-text("Tes kirim ke grup")').first().click();
    await page.waitForSelector('.alert-message, #alert-container .alert', {timeout: 15000})
      .catch(() => fails.push('Tes kirim ke grup: no alert'));
    await page.screenshot({path: OUT + 'developer_tes.jpg', quality: 70});
  } else console.log('Tes kirim ke grup: skipped (Telegram is set up here)');
  await dialog(page, 'Administrator setelan-kamera');
  // a value typed in the form is what the feature reads (integration); the site's own value put back after
  const lama = await page.evaluate(() => cur_frm.doc.batas_menit || '');
  await page.evaluate(async () => { cur_frm.set_value('batas_menit', '3'); await cur_frm.save(); });
  await page.waitForTimeout(1500);
  check(py('print(frappe.db.get_single_value("Setelan Kamera", "batas_menit"))') === '3', 'the form did not store batas_menit');
  check(py('from bpt import baca_manual\nprint(baca_manual._angka("bpt_kamera_batas_menit", 1))') === '3.0', 'baca_manual does not read the form');
  await page.evaluate(async v => { cur_frm.set_value('batas_menit', v); await cur_frm.save(); }, lama);
  await page.waitForTimeout(1000);
  await dialog(page, 'Administrator save');
  for (const path of ['/desk/baca-kamera', '/desk/retest-demo', '/desk/spbe-demo', '/desk/company', '/desk/perangkat-lokasi']) {
    await pergi(page, path);
    check(!(await page.locator('text=Halaman tidak ditemukan').count()), `${path}: not found`);
    await dialog(page, 'Administrator ' + path);
  }
  // the desktop icon opens the Developer sidebar's first link
  await pergi(page, '/desk');
  await page.locator('.desktop-icon:has-text("Developer"), [data-label="Developer"]').first().click({timeout: 15000})
    .catch(() => fails.push('no Developer tile on the desktop'));
  await page.waitForTimeout(3000);
  check(/setelan-kamera/.test(page.url()), 'the Developer tile opened ' + page.url());
  await page.screenshot({path: OUT + 'developer_ikon.jpg', quality: 70});
  await dialog(page, 'Administrator desk');
  await page.context().close();

  // an owner: nothing of it
  page = await open('pemilik@sumedang.test', '/desk', {izin4xx: true});
  check(!(await page.evaluate(() => (frappe.boot.desktop_icons || []).some(i => i.label === 'Developer'))), 'the owner has the Developer icon');
  check((await SB(page, 'developer')) === null, 'the owner has the Developer sidebar');
  const st = await page.evaluate(async () => (await fetch('/api/method/bpt.baca_manual.status', {headers: {'X-Frappe-CSRF-Token': frappe.csrf_token}})).status);
  check(st === 403, 'the owner called bpt.baca_manual.status: ' + st);
  page.errs.length = 0;  // the refused call above
  await dialog(page, 'pemilik');
  await page.context().close();
} finally {
  for (const sid of sids) py(`frappe.db.delete("Sessions", {"sid": ${JSON.stringify(sid)}}); frappe.db.commit()`);
  await browser.close();
}
if (fails.length) { console.log(fails.join('\n')); process.exit(1); }
console.log('developer_desk: lulus');
