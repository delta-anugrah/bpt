// The short profile form (public/js/user.js `ringkas`, Abel 2026-12-20) in real Desk on bpt.localhost:8001 (env CRAWL_SITE
// names another tunggal site, BPT_PORT another port). Needs `bench start` and seed_demo's users. As pertamina, mor3, SMD's owner and operator and
// CNR's operator: their own /desk/user/<email> shows only Detail Pengguna, Pengaturan (Change Password alone) and Sesi, no
// comment box, timeline or side panel, no "Reset Password"/"Reset OTP Secret"; the hidden screens (User list, another
// user, Comment, Version, User Permission, Workspace, Email Account, ...) typed as a URL land on the Desk home, and the
// search bar offers none of them (after the bar's own deduplicate, where blokir.bundle.js drops blocked screens). As Administrator the full form stays (Komentar and the Roles tab). Fails on any dialog
// or JS error. Last line `profil_desk: lulus`. Stills to out/profil_*.jpg.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'bpt.localhost';
// every wait; a busy dev server (werkzeug, one request at a time) can need minutes per Desk page: PROFIL_MS=600000
const MS = Number(process.env.PROFIL_MS) || 90000;
const py = code => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(SITE)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
// another bench job on the dev site can hold the Sessions lock past MariaDB's lock wait (error 1205): try again
const login = user => {
  for (let i = 1; ; i++) {
    try { return masuk(user); } catch (e) { if (i === 3 || !/1205|Lock wait/.test(String(e.stderr))) throw e; }
  }
};
const masuk = user => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); };
const base = `http://${SITE}:${process.env.BPT_PORT || 8001}`;
const JAGA = `(() => { if (window.__dialog) return; window.__dialog = [];
  for (const n of ['msgprint', 'throw']) { const o = frappe[n]; frappe[n] = function (...a) { window.__dialog.push(String(a[0]?.message || a[0] || '')); return o.apply(this, a); }; } })()`;

// screens a profile must not lead to; each typed as a URL must end on the Desk home
const TERTUTUP = ['/desk/user', '/desk/user/Administrator', '/desk/comment', '/desk/version', '/desk/user-permission',
  '/desk/workspace', '/desk/email-account', '/desk/social-login-key', '/desk/role', '/desk/activity-log',
  '/desk/communication', '/desk/sales-invoice', '/desk/setelan-akses', '/desk/kunci-api'];
const KATA = ['user', 'pengguna', 'komentar', 'comment', 'email', 'surel', 'workspace', 'social', 'version', 'role', 'izin', 'permission'];
const RUTE_TERTUTUP = /^(user|comment|version|user-permission|workspace|email-account|social-login-key|role|activity-log|communication)(\/|$)/;

async function halaman(user) {
  const sid = login(user);
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}});
  const page = await ctx.newPage();
  page.setDefaultNavigationTimeout(MS);
  page.setDefaultTimeout(MS);
  page.errs = [];
  page.on('pageerror', e => page.errs.push('js: ' + e.message));
  await page.goto(`${base}/app?sid=${sid}`);
  return page;
}
async function buka(page, path) {
  await page.goto(base + path);
  await page.waitForFunction(() => window.frappe?.boot && window.frappe?.router, null, {timeout: MS});
  await page.evaluate(JAGA);
}
// a refused route lands on the Desk home (blokir.bundle.js); a slow dev server may take a while to get there
async function dipulangkan(page, path, ketik) {
  if (ketik) await buka(page, path);
  else await page.evaluate(p => frappe.set_route(...p.replace(/^\/desk\//, '').split('/').map(decodeURIComponent)), path);
  await page.waitForURL(u => /^\/(desk|app)\/?$/.test(new URL(u).pathname), {timeout: MS / 5}).catch(() => {});
  return new URL(page.url()).pathname.replace(/\/$/, '');
}
// the tabs render before the form's refresh handlers run (they wait for pending calls on a slow server): wait for
// Frappe's ajax queue to drain, then a moment for refresh itself
async function settle(page) {
  await page.evaluate(() => new Promise(r => frappe.after_ajax(r)));
  await page.waitForTimeout(2000);
}
const terlihat =(page, sel) => page.$$eval(sel, els => els.filter(e => e.offsetParent !== null).map(e => e.textContent.trim().replace(/\s+/g, ' ')));

async function profil(user, siapa) {
  const page = await halaman(user);
  await buka(page, '/desk/user/' + encodeURIComponent(user));
  await page.waitForFunction(u => cur_frm?.docname === u && document.querySelectorAll('.form-tabs-list .nav-link').length, user, {timeout: MS});
  await settle(page);
  const tab = await terlihat(page, '.form-tabs-list .nav-link');
  check(JSON.stringify(tab) === JSON.stringify(['Detail Pengguna', 'Pengaturan', 'Sesi']), `${siapa}: tabs ${JSON.stringify(tab)}`);
  await page.screenshot({path: OUT + `profil_${siapa}_detail.jpg`, type: 'jpeg', quality: 80});
  await page.click('.form-tabs-list .nav-link:text-is("Pengaturan")');
  await page.waitForTimeout(500);
  const bagian = await terlihat(page, '.tab-pane.active .section-head');
  check(bagian.length === 1 && /sandi|password/i.test(bagian[0]), `${siapa}: Pengaturan sections ${JSON.stringify(bagian)}`);
  check(await page.isVisible('.tab-pane.active [data-fieldname=new_password] input'), `${siapa}: the new password field is not open`);
  await page.screenshot({path: OUT + `profil_${siapa}_pengaturan.jpg`, type: 'jpeg', quality: 80});
  check(!(await page.isVisible('.form-footer .comment-box')), `${siapa}: the comment box shows`);
  check(!(await page.isVisible('.form-footer .timeline')), `${siapa}: the timeline shows`);
  check(!(await page.isVisible('.layout-side-section .form-sidebar')), `${siapa}: the side panel shows`);
  const tombol = await page.evaluate(() => [...document.querySelectorAll('.inner-group-button .dropdown-item')].map(e => e.textContent.trim()));
  check(!tombol.some(t => /Reset|Atur Ulang/.test(t)), `${siapa}: a reset item in the Password menu: ${tombol}`);
  // the search bar's own option builders, as awesome_bar.build_options calls them
  for (const kata of KATA) {
    const rute = await page.evaluate(k => {
      const u = frappe.search.utils;
      const semua = [u.get_creatables(k), u.get_search_in_list(k), u.get_doctypes(k), u.get_reports(k), u.get_pages(k), u.get_desktop_icons(k)].flat();
      // through the bar's own last step, where blokir.bundle.js drops blocked screens (what the bar really shows)
      return frappe.search.AwesomeBar.prototype.deduplicate.call({}, semua).map(o => String(o.route?.join?.('/') ?? o.route ?? o.value ?? '').toLowerCase().replace(/^(list|form|desk)\//, ''));
    }, kata);
    const asing = rute.filter(r => RUTE_TERTUTUP.test(r.replace(/ /g, '-')));
    check(!asing.length, `${siapa}: search "${kata}" offers ${asing}`);
  }
  // typed into the address bar (a full load) for the first two, the rest through Desk's router like a clicked link
  for (const [i, path] of TERTUTUP.entries()) {
    const di = await dipulangkan(page, path, i < 2);
    check(di === '/desk' || di === '/app', `${siapa}: ${path} stays open at ${di}`);
  }
  const dialog = await page.evaluate(() => window.__dialog || []);
  check(!dialog.length, `${siapa}: a dialog: ${dialog.join(' | ').slice(0, 200)}`);
  check(!page.errs.length, `${siapa}: ${page.errs.join(' | ').slice(0, 300)}`);
  await page.context().close();
}

async function admin() {
  const page = await halaman('Administrator');
  await buka(page, '/desk/user/mor3%40contoh.test');
  await page.waitForFunction(() => cur_frm?.docname === 'mor3@contoh.test' && document.querySelectorAll('.form-tabs-list .nav-link').length, null, {timeout: MS});
  await settle(page);
  const tab = await terlihat(page, '.form-tabs-list .nav-link');
  check(tab.includes('Informasi Lainnya'), 'Administrator: Informasi Lainnya hidden: ' + tab);
  check(await page.isVisible('.form-footer .comment-box'), 'Administrator: the comment box is gone');
  await page.screenshot({path: OUT + 'profil_admin.jpg', type: 'jpeg', quality: 80});
  check(!page.errs.length, 'Administrator: ' + page.errs.join(' | ').slice(0, 300));
  await page.context().close();
}

for (const [u, s] of [['pertamina@contoh.test', 'pertamina'], ['mor3@contoh.test', 'mor3'], ['pemilik@sumedang.test', 'pemilik_smd'],
  ['operator@sumedang.test', 'operator_smd'], ['operator@chunur.test', 'operator_cnr']]) await profil(u, s);
await admin();
await browser.close();
if (fails.length) { console.log(fails.join('\n')); console.log('profil_desk: gagal'); process.exit(1); }
console.log('profil_desk: lulus');
