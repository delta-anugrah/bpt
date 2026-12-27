// Tambah Pelanggan in real Desk (bpt/pelanggan.py, 2026-12-27), as SMD's operator: the Pelanggan list has the button,
// the dialog saves, the same name again is refused, Ubah corrects the name, deactivates and activates, and a new Surat
// Jalan shows the customer by name. MBD's operator does not find it; Pertamina has no such list. Desk's own save and Frappe's title lookup are refused.
// Needs migrate, seed_demo and a bench serving this branch: BPT_BENCH, CRAWL_SITE (default bpt.localhost), BPT_PORT
// (default 8001). Commits throwaway customers "ZZ Uji …" and removes them. Stills out/pelanggan_*.jpg.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'bpt.localhost', BASE = `http://${SITE}:${process.env.BPT_PORT || 8001}`;
if (!SITE.endsWith('.localhost')) throw new Error('dev sites only');
const py = (code) => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(SITE)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = (user) => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
const BERSIH = `
for c in frappe.get_all("Customer", {"customer_name": ("like", "ZZ Uji %")}, pluck="name"):
    frappe.db.set_value("Customer", c, {"customer_primary_contact": None, "customer_primary_address": None})
    frappe.delete_doc("Customer", c, force=True, ignore_permissions=True, delete_permanently=True)
frappe.cache.delete(frappe.cache.make_key("bpt_pelanggan:operator@sumedang.test"))
frappe.db.commit()
`;
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); }, sids = [];

async function buka(user, lebar = 1440) {
  const sid = login(user);
  sids.push(sid);
  const page = await (await browser.newContext({viewport: {width: lebar, height: 900}})).newPage();
  page.on('pageerror', e => fails.push('js: ' + e.message));
  await page.goto(`${BASE}/app?sid=${sid}`);
  return page;
}
const ke = async (page, path) => {
  await page.goto(BASE + path);
  await page.waitForFunction(() => window.frappe?.csrf_token && window.frappe?.boot, null, {timeout: 30000});
};
const isi = (page, f, v) => page.fill(`.modal.show [data-fieldname="${f}"] input`, v);
const simpan = (page) => page.click('.modal.show .btn-primary');
const tutup = (page) => page.waitForFunction(() => !document.querySelector('.modal.show'), null, {timeout: 15000});
const LIST = '#page-List\\/Customer\\/List', TOMBOL = `${LIST} .page-head .primary-action`;

try {
  py(BERSIH);
  const op = await buka('operator@sumedang.test');
  await ke(op, '/desk/customer');
  await op.waitForSelector(`${TOMBOL}:has-text("Tambah Pelanggan")`, {timeout: 30000});
  await op.click(TOMBOL);
  await op.waitForSelector('.modal.show [data-fieldname="nama"] input');
  check(await op.locator('.modal.show [data-fieldname="perusahaan"]').count() === 0, 'an operator of one PT is asked for the PT');
  await isi(op, 'nama', 'ZZ Uji Pangkalan'); await isi(op, 'hp', '0812 3456 7890'); await isi(op, 'alamat', 'Jl. Uji 1'); await isi(op, 'kota', 'Sumedang');
  await op.waitForTimeout(400); // faded in
  await op.screenshot({path: OUT + 'pelanggan_tambah.jpg', type: 'jpeg', quality: 80});
  await simpan(op); await tutup(op);
  await op.waitForSelector(`${LIST} .list-row:has-text("ZZ Uji Pangkalan")`, {timeout: 15000});
  await op.screenshot({path: OUT + 'pelanggan_daftar.jpg', type: 'jpeg', quality: 80});
  const id = py('print(frappe.db.get_value("Customer", {"customer_name": "ZZ Uji Pangkalan"}))');
  check(id.startsWith('PLG-'), `ID ${id}`);

  await op.click(TOMBOL);
  await op.waitForSelector('.modal.show [data-fieldname="nama"] input');
  await isi(op, 'nama', 'zz uji  pangkalan'); await simpan(op);
  await op.waitForSelector('.modal.show >> text=sudah ada', {timeout: 15000});
  await op.screenshot({path: OUT + 'pelanggan_dobel.jpg', type: 'jpeg', quality: 80});

  await ke(op, `/desk/customer/${id}`);
  await op.click('#page-Customer .custom-actions button:has-text("Ubah")', {timeout: 30000});
  await op.waitForSelector('.modal.show [data-fieldname="nama"] input');
  check(await op.inputValue('.modal.show [data-fieldname="hp"] input') === '0812 3456 7890', 'Ubah: the phone is not filled in');
  await isi(op, 'nama', 'ZZ Uji Betul'); await op.uncheck('.modal.show [data-fieldname="aktif"] input');
  await op.screenshot({path: OUT + 'pelanggan_ubah.jpg', type: 'jpeg', quality: 80});
  await simpan(op); await tutup(op);
  check(py(`print(frappe.db.get_value("Customer", "${id}", ["customer_name", "disabled"]))`) === "('ZZ Uji Betul', 1)", 'Ubah did not store');
  // the form's own data was loaded again, and can be opened again
  await op.waitForFunction(() => cur_frm?.doc?.customer_name === 'ZZ Uji Betul', null, {timeout: 15000});
  await op.click('#page-Customer .custom-actions button:has-text("Ubah")');
  await op.waitForSelector('.modal.show [data-fieldname="aktif"] input');
  await op.check('.modal.show [data-fieldname="aktif"] input'); await simpan(op); await tutup(op);
  await op.screenshot({path: OUT + 'pelanggan_form.jpg', type: 'jpeg', quality: 80});

  // the name, not the ID, on a new Surat Jalan
  await ke(op, '/desk/delivery-note/new');
  const pel = op.locator('#page-Delivery\\ Note [data-fieldname="customer"] input').first();
  await pel.waitFor({timeout: 30000});
  await pel.click(); await pel.pressSequentially('ZZ Uji', {delay: 40});
  await op.locator('[role=option]:visible', {hasText: 'ZZ Uji Betul'}).first().click({timeout: 15000});
  await op.waitForFunction((c) => cur_frm?.doc?.customer === c && cur_frm.doc.customer_name === 'ZZ Uji Betul', id, {timeout: 15000});
  check(await pel.inputValue() === 'ZZ Uji Betul', `the DO shows "${await pel.inputValue()}"`);
  await op.screenshot({path: OUT + 'pelanggan_do.jpg', type: 'jpeg', quality: 80});

  const status = (page, method, args) => page.evaluate(async ([m, a]) => (await fetch('/api/method/' + m, {
    method: 'POST', headers: {'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': frappe.csrf_token}, body: JSON.stringify(a)})).status, [method, args]);
  check(await status(op, 'frappe.client.set_value', {doctype: 'Customer', name: id, fieldname: 'customer_name', value: 'x'}) === 403, 'Max saves a Customer through Desk');
  check(await status(op, 'frappe.client.insert', {doc: {doctype: 'Address', address_title: 'x', address_line1: 'x', city: 'x', country: 'Indonesia', address_type: 'Shipping'}}) === 403, 'Max inserts an Address');

  const lain = await buka('operator@mebidangro.test');
  await ke(lain, '/desk/customer');
  await lain.waitForSelector(TOMBOL, {timeout: 30000});
  check(await lain.locator(`${LIST} .list-row:has-text("ZZ Uji")`).count() === 0, 'MBD sees SMD’s customer');
  const kode = [['bpt.pelanggan.data', {pelanggan: id}], ['bpt.pelanggan.simpan', {nama: 'ZZ Uji Rebut', pelanggan: id}], ['frappe.desk.search.get_link_title', {doctype: 'Customer', docname: id}],
    ['frappe.model.mapper.map_docs', {method: 'frappe.desk.search.get_link_title', source_names: '["Customer"]', target_doc: {bpt_perusahaan: 'PT Sumedang Indah'}}]];
  for (const [m, a] of kode) check(await status(lain, m, a) === 403, `MBD: ${m} not refused`);
  const pert = await buka('pertamina@contoh.test');
  check(await status(pert, 'bpt.pelanggan.simpan', {nama: 'ZZ Uji Pertamina'}) === 403, 'Pertamina adds a customer');
  // a phone: the dialog fits
  const hp = await buka('operator@sumedang.test', 390);
  await ke(hp, '/desk/customer');
  await hp.click(TOMBOL, {timeout: 30000});
  await hp.waitForSelector('.modal.show [data-fieldname="nama"] input');
  check(await hp.evaluate(() => document.querySelector('.modal.show .modal-dialog').getBoundingClientRect().right <= innerWidth), 'the dialog is wider than a phone');
  await hp.screenshot({path: OUT + 'pelanggan_hp.jpg', type: 'jpeg', quality: 80});
} catch (e) {
  for (const [i, c] of browser.contexts().entries()) await c.pages()[0].screenshot({path: `${OUT}pelanggan_gagal${i}.jpg`, type: "jpeg", quality: 80});
  fails.push(String(e).split('\n').slice(0, 4).join(' '));
} finally {
  await browser.close();
  py(BERSIH + sids.map((s) => `frappe.db.delete("Sessions", {"sid": "${s}"})`).join('\n') + '\nfrappe.db.commit()');
}
console.log(fails.length ? 'pelanggan_desk: GAGAL\n- ' + fails.join('\n- ') : 'pelanggan_desk: lulus');
process.exit(fails.length ? 1 : 0);
