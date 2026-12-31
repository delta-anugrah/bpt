// Master SPBE in real Desk on bpt.localhost:8001 (2026-12-17; env CRAWL_SITE names another tunggal site, BPT_PORT another port). Needs `bench start`
// and seed_demo's users. As mor3 (MOR 3's writer): open /desk/master-spbe, Tambah a company, a vehicle of it and two
// active crews of that company through the dialogs (no truck field: any crew drives any of its company's trucks), see
// each listed with its labels and the truck's empty "Riwayat tag"; then Tambah Data's wizard (a new company, one truck,
// one driver, saved at once) and the search box. As pertamina: MOR 3's lists with no Tambah, Tambah Data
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
  page.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource|Unauthorized|403|404/.test(m.text()) && page.errs.push('console: ' + m.text()));
  // the refused second crew answers 417 on purpose (an inline line, no dialog)
  page.on('response', r => r.status() >= 400 && !/socket\.io/.test(r.url()) && page.errs.push(`http ${r.status()} ${r.url()}`));
  const base = `http://${site}:${process.env.BPT_PORT || 8001}`;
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
const TAMBAH = '.bpt-master .fio-toolbar .tambah';  // the list's create action, in the table toolbar (Fiori, 2026-12-19)
const simpan = async (page) => page.click('.modal.show .btn-primary');
const tertutup = (page) => page.waitForSelector('.modal.show', {state: 'detached', timeout: 15000});
const tanda = String(Date.now()).slice(-6);
const KODE = `PW-${tanda}`, PT = `PT Uji Playwright ${tanda}`, PLAT = `ZZ ${tanda.slice(0, 4)} PW`, AWAK = `Awak Uji ${tanda}`;
const KODE2 = `PWZ-${tanda}`, PT2 = `PT Uji Wizard ${tanda}`, PLAT2 = `ZZ ${tanda.slice(2)} WZ`, AWAK2 = `Driver Wizard ${tanda}`;

async function mor3() {
  const page = await open(SITE, 'mor3@contoh.test', '/desk/master-spbe');
  await page.waitForSelector('.bpt-master .bungkus table, .bpt-master .bungkus .kosong', {timeout: 30000});
  check(await page.$eval('.bpt-master .f-mor', s => s.value) === 'MOR 3', 'mor3: the MOR select is not MOR 3');
  check(JSON.stringify(await page.$$eval('.bpt-master .f-mor option', o => o.map(x => x.value))) === '["MOR 3"]', 'mor3 is offered another MOR');
  check(!(await page.isVisible('.bpt-master .f-mor')), 'mor3: a MOR filter with one MOR to pick');
  // a company
  await page.click(TAMBAH);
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
  await page.click(TAMBAH);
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
  // two active crews of the same company: both saved, no truck field (any crew drives any of its trucks)
  await tab(page, 'awak');
  const awak = async (nama) => {
    await page.click(TAMBAH);
    await page.waitForSelector('.modal.show input[data-fieldname=nama]');
    check(!(await page.$('.modal.show [data-fieldname=vehicle_id]')), 'mor3: the crew dialog still has a truck field');
    await page.fill('.modal.show input[data-fieldname=nama]', nama);
    if (ptId) await page.selectOption('.modal.show select[data-fieldname=company_id]', ptId);
    await simpan(page);
    await tertutup(page).catch(() => fails.push(`mor3: the crew dialog stayed open for ${nama}`));
    await page.waitForSelector(`.bpt-master tr:has(.nomor:text-is("${nama}"))`, {timeout: 15000}).catch(() => fails.push(`mor3: crew ${nama} is not listed`));
  };
  await awak(AWAK);
  await awak(AWAK + ' Dua');
  // every list says when a row was made (Abel 2026-12-28)
  for (const [t, nama] of [['perusahaan', PT], ['kendaraan', PLAT], ['awak', AWAK]]) {
    await tab(page, t);
    const isi = await page.$eval(`.bpt-master tr:has(.nomor:text-is("${nama}"))`, tr => {
      const i = [...tr.closest('table').tHead.rows[0].cells].findIndex(th => th.textContent === 'Dibuat');
      return i < 0 ? 'no column' : tr.cells[i].textContent;
    }).catch(e => String(e));
    check(/^\d\d-\d\d-\d{4} \d\d:\d\d$/.test(isi), `mor3: Dibuat on ${t}: ${isi}`);
  }
  // Face ID (2026-12-31): a crew no gate reported on reads "Belum diketahui", and the filter keeps or drops it
  await tab(page, 'awak');
  const barisAwak = `.bpt-master tr:has(.nomor:text-is("${AWAK}"))`;
  check(/Belum diketahui/.test(await page.textContent(barisAwak)), 'mor3: no Face ID status on the new crew');
  await page.selectOption('.bpt-master .f-wajah', 'ada');
  check(!(await page.$(barisAwak)), 'mor3: the Face ID filter "Terdaftar" keeps a crew without a status');
  await page.selectOption('.bpt-master .f-wajah', '');
  await page.waitForSelector(barisAwak, {timeout: 5000}).catch(() => fails.push('mor3: clearing the Face ID filter does not bring the crew back'));
  await page.screenshot({path: OUT + 'master_mor3_awak.jpg', type: 'jpeg', quality: 85});
  await wizard(page);
  check(!RAW.test(await teks(page)), `mor3: a raw code on the page: ${RAW.exec(await teks(page))}`);
  await page.screenshot({path: OUT + 'master_mor3.jpg', type: 'jpeg', quality: 85});
  await tutup(page, 'mor3');
}

// Tambah Data (2026-12-22): one new company, one truck and one driver through the four steps and one save, then the
// lists' search box
const WZ = '.bpt-wizard.show';
const pesanWz = (page) => page.textContent(`${WZ} .galat`).catch(() => '');
async function wizard(page) {
  await page.click('.bpt-master .fio-kepala .tambah-data');
  await page.waitForSelector(`${WZ} .langkah-wizard li.aktif`);
  await page.click(`${WZ} .saklar button[data-mode=baru]`);
  await page.click(`${WZ} .btn-primary`);  // Lanjut with no name: an inline message, no dialog, no call
  check(/Isi nama perusahaan/.test(await pesanWz(page)), 'wizard: no inline message for an empty company name');
  await page.fill(`${WZ} input[data-kunci=nama]`, PT2);
  check(/^TRP-/.test(await page.inputValue(`${WZ} input[data-kunci=code]`)), 'wizard: no code suggested from the name');
  await page.fill(`${WZ} input[data-kunci=code]`, KODE2);
  await page.click(`${WZ} .btn-primary`);
  await page.waitForSelector(`${WZ} input[data-kunci=plate]`);
  await page.fill(`${WZ} input[data-kunci=plate]`, PLAT2);
  await page.fill(`${WZ} input[data-kunci=capacity_cylinders]`, '560');
  await page.click(`${WZ} .btn-primary`);
  await page.waitForSelector(`${WZ} .baris-isian.supir input[data-kunci=nama]`);
  await page.fill(`${WZ} .baris-isian.supir input[data-kunci=nama]`, AWAK2);
  await page.click(`${WZ} .btn-primary`);
  await page.waitForSelector(`${WZ} .ringkas`);
  const ringkas = await page.textContent(`${WZ} .badan-langkah`);
  check([PT2, PLAT2, AWAK2, '560 tabung'].every(x => ringkas.includes(x)), `wizard: the summary lacks a row: ${ringkas.slice(0, 300)}`);
  await page.screenshot({path: OUT + 'master_wizard.jpg', type: 'jpeg', quality: 85});
  await page.click(`${WZ} .btn-primary`);  // Simpan
  await page.waitForSelector(WZ, {state: 'detached', timeout: 15000}).catch(async () => fails.push(`wizard: stayed open: ${await pesanWz(page)}`));
  for (const [t, nama] of [['awak', AWAK2], ['perusahaan', PT2], ['kendaraan', PLAT2]]) {
    await tab(page, t);
    await page.waitForSelector(`.bpt-master tr:has(.nomor:text-is("${nama}"))`, {timeout: 15000}).catch(() => fails.push(`wizard: ${nama} is not listed on ${t}`));
  }
  // search: the plate typed without spaces in lower case finds exactly that truck; a made-up text finds nothing
  await page.fill('.bpt-master .f-cari', PLAT2.replace(/ /g, '').toLowerCase());
  const plat = await page.$$eval('.bpt-master tbody tr .nomor', n => n.map(x => x.textContent));
  check(plat.length === 1 && plat[0] === PLAT2, `search: expected only ${PLAT2}, got ${plat}`);
  await page.fill('.bpt-master .f-cari', 'tidak-ada-xyz');
  check(/Tidak ada kendaraan yang cocok/.test(await page.textContent('.bpt-master .bungkus')), 'search: no "nothing matches" line');
  await page.fill('.bpt-master .f-cari', '');
  check((await page.$$('.bpt-master tbody tr')).length > 1, 'search: clearing it does not bring the list back');
}

async function pertamina() {
  const page = await open(SITE, 'pertamina@contoh.test', '/desk/master-spbe');
  await page.waitForSelector('.bpt-master .f-mor option[value="MOR 3"]', {state: 'attached', timeout: 30000});
  check(await page.isVisible('.bpt-master .f-mor'), 'pertamina: no MOR filter');
  await page.selectOption('.bpt-master .f-mor', 'MOR 3');
  await page.waitForSelector(`.bpt-master tr:has(.nomor:text-is("${PT}"))`, {timeout: 15000}).catch(() => fails.push('pertamina: MOR 3 does not list the new company'));
  for (const t of ['perusahaan', 'kendaraan', 'awak']) {
    await tab(page, t);
    check(!(await page.$(TAMBAH + ':visible')), `pertamina: offered Tambah on ${t}`);
    check(!(await page.$('.bpt-master button:text-is("Ubah")')), `pertamina: offered Ubah on ${t}`);
    check(!(await page.$('.bpt-master .tambah-data')), `pertamina: offered Tambah Data on ${t}`);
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
  // the rows this test made, by name: the suggested code can replace the typed one (mode tunggal: no change log to follow)
  py(SITE, `pt = frappe.get_all("Perusahaan SPBE", {"nama": ("in", ${JSON.stringify([PT, PT2])})}, pluck="name")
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
