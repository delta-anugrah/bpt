// Master SPBE in real Desk on bpt.localhost:8001 (2026-12-17; env CRAWL_SITE names another tunggal site). Needs `bench start`
// and seed_demo's users. As mor3 (MOR 3's writer): open /desk/master-spbe, Tambah a company, a vehicle of it and a crew on
// that truck through the dialogs, see each listed with its labels, the truck's empty "Riwayat tag", and a second active
// crew on the same truck refused with an inline line (the dialog stays open). As pertamina: MOR 3's lists with no Tambah
// or Ubah (Riwayat tag only). No raw code (SKID_TANK, TRANSPORTER, ACTIVE...) on the page. Fails on any Frappe dialog, JS
// error or HTTP 4xx/5xx. Deletes the rows it made at the end. Last line `master_desk: lulus`. Stills to out/master_*.jpg.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'bpt.localhost';  // a mode tunggal site with seed_demo's users
const py = (site, code) => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(site)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = (site, user) => py(site, `from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True  # the bench's own session: no OTP on the cloud (replikasi/akun.py)
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
const exe = process.env.BPT_CHROME || undefined;
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: exe, headless: true, args: ['--use-angle=metal',
  ...(process.env.BPT_HOST_IP ? ['--host-resolver-rules=MAP *.localhost ' + process.env.BPT_HOST_IP] : [])]});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); }, sids = [];

// every dialog Frappe would show is recorded
const JAGA = `(() => { if (window.__dialog) return; window.__dialog = [];
  for (const n of ['msgprint', 'throw']) { const o = frappe[n]; frappe[n] = function (...a) { window.__dialog.push(String(a[0]?.message || a[0] || '')); return o.apply(this, a); }; } })()`;

async function open(site, user, path) {
  const sid = login(site, user);
  sids.push([site, sid]);
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}});
  const page = await ctx.newPage();
  page.setDefaultNavigationTimeout(Number(process.env.KENDARAAN_NAV_MS) || 30000);
  page.errs = [];
  page.on('pageerror', e => page.errs.push('js: ' + e.message));
  // a dev site prints a refusal's traceback to the console (allow_error_traceback); the expected one is no error here
  page.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource|Unauthorized|403|404|Satu truk satu awak/.test(m.text()) && page.errs.push('console: ' + m.text()));
  // the refused second crew answers 417 on purpose (an inline line, no dialog)
  page.on('response', r => r.status() >= 400 && !(r.status() === 417 && /simpan_awak/.test(r.url())) && !/socket\.io/.test(r.url()) && page.errs.push(`http ${r.status()} ${r.url()}`));
  const base = `http://${site}:8001`;
  await page.goto(`${base}/app?sid=${sid}`);
  await page.goto(base + path);
  await page.waitForFunction(() => window.frappe?.csrf_token && window.frappe?.boot, null, {timeout: 30000});
  await page.evaluate(JAGA);
  return page;
}
const tutup = async (page, siapa) => {
  const dialog = await page.evaluate(() => window.__dialog || []);
  check(!dialog.length, `${siapa}: a dialog: ${dialog.join(' | ').slice(0, 200)}`);
  check(!page.errs.length, `${siapa}: ${page.errs.join(' | ').slice(0, 600)}`);
  await page.context().close();
};
const RAW = /\b(SKID_TANK|AGENT_TRUCK|OWNER|TRANSPORTER|AGENT|DRIVER|ACTIVE|INACTIVE|BLOCKED|LOST|REPLACED)\b/;
const teks = page => page.evaluate(() => document.body.innerText);
// each list is its own sidebar item (Abel 2026-12-17), marked active by the page
const tab = async (page, nama) => {
  await page.click(`.item-anchor[href*="master-spbe?tab=${nama}"]`);
  await page.waitForTimeout(400);
  const aktif = await page.$$eval('.active-sidebar .item-anchor', a => a.map(x => x.getAttribute('href')));
  check(aktif.length === 1 && aktif[0].endsWith(`tab=${nama}`), `tab ${nama} is not the one active sidebar item: ${aktif}`);
};
const simpan = async (page) => page.click('.modal.show .btn-primary');
const tertutup = (page) => page.waitForSelector('.modal.show', {state: 'detached', timeout: 15000});
const tanda = String(Date.now()).slice(-6);
const KODE = `PW-${tanda}`, PT = `PT Uji Playwright ${tanda}`, PLAT = `ZZ ${tanda.slice(0, 4)} PW`, AWAK = `Awak Uji ${tanda}`;

async function mor3() {
  const page = await open(SITE, 'mor3@contoh.test', '/desk/master-spbe');
  await page.waitForSelector('.bpt-master .bungkus table, .bpt-master .bungkus .kosong', {timeout: 30000});
  check(await page.$eval('.bpt-master .f-mor', s => s.value) === 'MOR 3', 'mor3: the MOR select is not MOR 3');
  check(JSON.stringify(await page.$$eval('.bpt-master .f-mor option', o => o.map(x => x.value))) === '["MOR 3"]', 'mor3 is offered another MOR');
  // a company
  await page.click('.page-actions .primary-action');
  await page.waitForSelector('.modal.show input[data-fieldname=nama]');
  await page.fill('.modal.show input[data-fieldname=nama]', PT);
  await page.fill('.modal.show input[data-fieldname=code]', KODE);
  await page.screenshot({path: OUT + 'master_mor3_perusahaan.jpg', type: 'jpeg', quality: 85});
  await simpan(page);
  await tertutup(page).catch(() => fails.push('mor3: the company dialog stayed open'));
  const barisPt = `.bpt-master tr:has(.nomor:text-is("${PT}"))`;
  await page.waitForSelector(barisPt, {timeout: 15000}).catch(() => fails.push('mor3: the new company is not listed'));
  check(/Transportir/.test(await page.textContent(barisPt).catch(() => '')) && /Aktif/.test(await page.textContent(barisPt).catch(() => '')), 'mor3: the company row lacks its labels');
  // a vehicle of it
  await tab(page, 'kendaraan');
  await page.click('.page-actions .primary-action');
  await page.waitForSelector('.modal.show input[data-fieldname=plate]');
  await page.fill('.modal.show input[data-fieldname=plate]', PLAT.toLowerCase());
  const ptId = await page.$$eval('.modal.show select[data-fieldname=company_id] option', (o, k) => o.find(x => x.textContent.includes(k))?.value, KODE);
  check(!!ptId, 'mor3: the vehicle dialog does not offer the new company');
  if (ptId) await page.selectOption('.modal.show select[data-fieldname=company_id]', ptId);
  await page.fill('.modal.show input[data-fieldname=capacity_kg]', '5000');
  await simpan(page);
  await tertutup(page).catch(() => fails.push('mor3: the vehicle dialog stayed open'));
  const barisK = `.bpt-master tr:has(.nomor:text-is("${PLAT}"))`;
  await page.waitForSelector(barisK, {timeout: 15000}).catch(() => fails.push(`mor3: the vehicle ${PLAT} is not listed (plate normalised?)`));
  check(/Skid tank/.test(await page.textContent(barisK).catch(() => '')), 'mor3: the vehicle row lacks "Skid tank"');
  await page.click(`${barisK} button:text-is("Riwayat tag")`);
  await page.waitForSelector('.modal.show :text("Truk ini belum punya tag RFID.")', {timeout: 10000}).catch(() => fails.push('mor3: Riwayat tag of a new truck'));
  await page.click('.modal.show .btn-modal-close');
  await tertutup(page).catch(() => {});
  // a crew on that truck, then a second active one refused inline
  await tab(page, 'awak');
  const awak = async (nama) => {
    await page.click('.page-actions .primary-action');
    await page.waitForSelector('.modal.show input[data-fieldname=nama]');
    await page.fill('.modal.show input[data-fieldname=nama]', nama);
    if (ptId) await page.selectOption('.modal.show select[data-fieldname=company_id]', ptId);
    const kId = await page.$$eval('.modal.show select[data-fieldname=vehicle_id] option', (o, p) => o.find(x => x.textContent === p)?.value, PLAT);
    check(!!kId, 'mor3: the crew dialog does not offer the new truck for its company');
    if (kId) await page.selectOption('.modal.show select[data-fieldname=vehicle_id]', kId);
    await simpan(page);
  };
  await awak(AWAK);
  await tertutup(page).catch(() => fails.push('mor3: the crew dialog stayed open'));
  const barisA = `.bpt-master tr:has(.nomor:text-is("${AWAK}"))`;
  await page.waitForSelector(barisA, {timeout: 15000}).catch(() => fails.push('mor3: the new crew is not listed'));
  check((await page.textContent(barisA).catch(() => '')).includes(PLAT), 'mor3: the crew row lacks its truck');
  await awak(AWAK + ' Dua');
  await page.waitForSelector('.modal.show .galat:has-text("Satu truk satu awak")', {timeout: 10000}).catch(() => fails.push('mor3: no inline refusal of a second active crew'));
  await page.screenshot({path: OUT + 'master_mor3_awak_ditolak.jpg', type: 'jpeg', quality: 85});
  await page.click('.modal.show .btn-modal-close');
  await tertutup(page).catch(() => {});
  check(!RAW.test(await teks(page)), `mor3: a raw code on the page: ${RAW.exec(await teks(page))}`);
  await page.screenshot({path: OUT + 'master_mor3.jpg', type: 'jpeg', quality: 85});
  await tutup(page, 'mor3');
}

async function pertamina() {
  const page = await open(SITE, 'pertamina@contoh.test', '/desk/master-spbe');
  await page.waitForSelector('.bpt-master .f-mor option[value="MOR 3"]', {state: 'attached', timeout: 30000});
  await page.selectOption('.bpt-master .f-mor', 'MOR 3');
  await page.waitForSelector(`.bpt-master tr:has(.nomor:text-is("${PT}"))`, {timeout: 15000}).catch(() => fails.push('pertamina: MOR 3 does not list the new company'));
  for (const t of ['perusahaan', 'kendaraan', 'awak']) {
    await tab(page, t);
    check(!(await page.$('.page-actions .primary-action:visible')), `pertamina: offered Tambah on ${t}`);
    check(!(await page.$('.bpt-master button:text-is("Ubah")')), `pertamina: offered Ubah on ${t}`);
  }
  await tab(page, 'kendaraan');
  check(!!(await page.$('.bpt-master button:text-is("Riwayat tag")')), 'pertamina: no Riwayat tag');
  check(!RAW.test(await teks(page)), `pertamina: a raw code on the page: ${RAW.exec(await teks(page))}`);
  await page.screenshot({path: OUT + 'master_pertamina.jpg', type: 'jpeg', quality: 85});
  await tutup(page, 'pertamina');
}

try {
  await mor3();
  await pertamina();
} catch (e) { fails.push('crash: ' + (e.stack || e)); }
finally {
  // the rows this test made (mode tunggal: no change log to follow)
  py(SITE, `kode = ${JSON.stringify(KODE)}
pt = frappe.get_all("Perusahaan SPBE", {"code": kode}, pluck="name")
if pt:
    frappe.db.delete("Awak SPBE", {"company_id": ("in", pt)})
    frappe.db.delete("Kendaraan SPBE", {"company_id": ("in", pt)})
    frappe.db.delete("Perusahaan SPBE", {"name": ("in", pt)})
frappe.db.commit()`);
  for (const [site, sid] of sids) py(site, `frappe.db.delete("Sessions", {"sid": ${JSON.stringify(sid)}}); frappe.db.commit()`);
  await browser.close();
}
if (fails.length) { console.log(fails.join('\n')); console.log('master_desk: GAGAL'); process.exit(1); }
console.log('master_desk: lulus');
