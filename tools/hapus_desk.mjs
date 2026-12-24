// Deleting SPBE data in real Desk (bpt/hapus.py, 2026-12-24). Needs seed_demo's users and a bench serving this branch:
// CRAWL_SITE (default bpt.localhost, a dev site) and HAPUS_PORT (default 8001). It makes a throwaway SPBE with masters, a
// document, two visits and two PCs. As Administrator: tick and delete a visit on Data Kendaraan, a company with its truck
// and crew on Master SPBE, the document on Dokumen SPA/LO; delete a revoked PC from the Perangkat Lokasi list (the living
// one is refused); then "Hapus SPBE beserta datanya" on the SPBE form after typing the code. As mor3: no checkbox.
// Cleans up what is left. Last line `hapus_desk: lulus`. Stills to out/hapus_*.jpg.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'bpt.localhost', BASE = `http://${SITE}:${process.env.HAPUS_PORT || 8001}`;
const py = (code) => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(SITE)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = (user) => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); }, sids = [];
const KODE = 'ZZPWH';
const BERSIH = `
for dt in ("Mutasi Stok SPBE", "Kunjungan SPBE", "Dokumen SPBE"):
    frappe.db.delete(dt, {"spbe": ("like", "ZZPWH%")})
for dt in ("Awak SPBE", "Kendaraan SPBE", "Perusahaan SPBE"):
    frappe.db.delete(dt, {"name": ("like", "zzpwh-%")})
frappe.db.delete("Perangkat Lokasi", {"spbe": ("like", "ZZPWH%")})
frappe.db.delete("SPBE", {"name": ("like", "ZZPWH%")})
frappe.db.delete("Deleted Document", {"deleted_name": ("like", "zzpwh%")})
frappe.db.delete("Deleted Document", {"deleted_name": ("like", "PL-ZZPWH%")})
`;
const ada = (dt, name) => py(`print(int(bool(frappe.db.exists(${JSON.stringify(dt)}, ${JSON.stringify(name)}))))`) === '1';
const dihapus = (dt, name) => py(`print(int(bool(frappe.db.get_value(${JSON.stringify(dt)}, ${JSON.stringify(name)}, "deleted_at"))))`) === '1';

async function buka(user) {
  const sid = login(user);
  sids.push(sid);
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}});
  const page = await ctx.newPage();
  page.errs = [];
  page.on('pageerror', e => page.errs.push('js: ' + e.message));
  page.on('response', r => r.status() >= 400 && !/socket\.io/.test(r.url()) && page.errs.push(`http ${r.status()} ${r.url()}`));
  await page.goto(`${BASE}/app?sid=${sid}`);
  return page;
}
const ke = async (page, path) => {
  await page.goto(BASE + path);
  await page.waitForFunction(() => window.frappe?.csrf_token && window.frappe?.boot, null, {timeout: 30000});
};
// tick the row holding `teks`, press Hapus (1), confirm; `cek` reads the confirmation's words
async function centangHapus(page, akar, teks, cek) {
  const baris = page.locator(`${akar} table tbody tr:visible`, {hasText: teks});
  await baris.first().waitFor({timeout: 30000});
  await baris.first().locator('input[type=checkbox]').check();
  await page.locator(`${akar} .hapus-terpilih`, {hasText: 'Hapus (1)'}).click();
  const kata = await page.locator('.modal.show .modal-body').innerText();
  check(cek.test(kata), `${akar}: the confirmation says "${kata}"`);
  await page.screenshot({path: `${OUT}hapus_${akar.slice(5)}.jpg`, type: 'jpeg', quality: 80});
  await page.click('.modal.show .btn-danger');
  await page.waitForSelector('.modal.show', {state: 'detached', timeout: 15000});
  await baris.first().waitFor({state: 'detached', timeout: 15000});
}

try {
  py(BERSIH + `
kini = frappe.utils.now_datetime()
def b(dt, **k): frappe.get_doc({"doctype": dt, "created_at": kini, "updated_at": kini, **k}).db_insert()
b("SPBE", name="${KODE}", kode="${KODE}", nama_spbe="ZZPWH Uji Hapus", mor="MOR 3")
b("Perusahaan SPBE", name="zzpwh-pt", mor="MOR 3", spbe="${KODE}", code="ZZPWH", nama="PT ZZPWH", kind="AGENT", status="ACTIVE")
b("Kendaraan SPBE", name="zzpwh-truk", mor="MOR 3", spbe="${KODE}", plate_display="ZZ 1 PWH", plate_key="ZZ1PWH", type="AGENT_TRUCK", company_id="zzpwh-pt", company_name="PT ZZPWH", status="ACTIVE")
b("Awak SPBE", name="zzpwh-awak", mor="MOR 3", spbe="${KODE}", nama="ZZPWH Awak", role="DRIVER", company_id="zzpwh-pt", status="ACTIVE")
b("Dokumen SPBE", name="zzpwh-dok", spbe="${KODE}", type="LO", number="ZZPWH/1", nomor_kunci="LO:ZZPWH/1", status="OPEN", sumber="Cloud", company_name="PT ZZPWH", valid_from=kini, valid_to=kini)
for i in (1, 2): b("Kunjungan SPBE", name=f"zzpwh-kj{i}", spbe="${KODE}", state="COMPLETED", plate=f"ZZ {i} PWH", vehicle_type="AGENT_TRUCK", gate_in_at=kini, gate_out_at=kini)
b("Perangkat Lokasi", name="PL-ZZPWH1", jenis="SPBE", spbe="${KODE}", status="Aktif", terakhir_lapor=kini)
b("Perangkat Lokasi", name="PL-ZZPWH2", jenis="SPBE", spbe="${KODE}", status="Dicabut")
frappe.db.commit()`);

  const mor = await buka('mor3@contoh.test');
  for (const [path, akar] of [['/desk/master-spbe?tab=perusahaan', '.bpt-master'], ['/desk/dokumen-spa-lo', '.bpt-dokumen'], ['/desk/data-kendaraan', '.bpt-kendaraan']]) {
    await ke(mor, path);
    await mor.waitForSelector(`${akar} table tbody tr`, {timeout: 30000});
    check(!(await mor.$(`${akar} table input[type=checkbox]`)), `mor3 is offered delete on ${path}`);
  }
  const tolak = await mor.evaluate(() => fetch('/api/method/bpt.hapus.hapus', {method: 'POST',
    headers: {'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': frappe.csrf_token}, body: JSON.stringify({jenis: 'dokumen', nama: ['zzpwh-dok']})}).then(r => r.status));
  check(tolak === 403 && !dihapus('Dokumen SPBE', 'zzpwh-dok'), `mor3's own call answered ${tolak}`);
  await mor.context().close();

  const page = await buka('Administrator');
  await ke(page, '/desk/data-kendaraan');
  await page.waitForSelector(`.bpt-kendaraan .pilih-spbe option[value=${KODE}]`, {state: 'attached', timeout: 30000});
  await page.selectOption('.bpt-kendaraan .pilih-spbe', KODE);
  await centangHapus(page, '.bpt-kendaraan', 'ZZ 1 PWH', /^1 kunjungan akan dihapus/);
  check(!ada('Kunjungan SPBE', 'zzpwh-kj1') && ada('Kunjungan SPBE', 'zzpwh-kj2'), 'the wrong visit went');
  await ke(page, '/desk/master-spbe?tab=perusahaan');
  if (await page.inputValue('.bpt-master .f-mor').catch(() => '') !== 'MOR 3') {
    await page.waitForSelector('.bpt-master .f-mor option[value="MOR 3"]', {state: 'attached', timeout: 30000});
    await page.selectOption('.bpt-master .f-mor', 'MOR 3');
  }
  await centangHapus(page, '.bpt-master', 'PT ZZPWH', /1 perusahaan akan dihapus, beserta 1 kendaraan dan 1 awak miliknya/);
  for (const [dt, n] of [['Perusahaan SPBE', 'zzpwh-pt'], ['Kendaraan SPBE', 'zzpwh-truk'], ['Awak SPBE', 'zzpwh-awak']]) check(dihapus(dt, n), `${n} is not marked deleted`);
  await ke(page, '/desk/dokumen-spa-lo');
  await centangHapus(page, '.bpt-dokumen', 'ZZPWH/1', /^1 dokumen akan dihapus/);
  check(dihapus('Dokumen SPBE', 'zzpwh-dok'), 'the document is not marked deleted');
  check(!page.errs.length, `pages: ${page.errs.join(' | ').slice(0, 600)}`);

  // Desk's own list: both PCs ticked, the living one stays
  await ke(page, `/desk/perangkat-lokasi?spbe=${KODE}`);
  await page.waitForSelector('.list-row-checkbox', {timeout: 30000});
  await page.locator('.list-row-container', {hasText: KODE}).nth(1).waitFor({timeout: 15000});
  for (const c of await page.locator('.list-row .list-row-checkbox').all()) await c.check();
  await page.locator('.actions-btn-group button').click();
  await page.locator('.actions-btn-group .dropdown-item', {hasText: /^\s*(Hapus|Delete)/}).click();
  await page.locator('.modal.show .btn-primary, .modal.show .btn-danger').first().click();
  await page.waitForTimeout(4000);
  check(!ada('Perangkat Lokasi', 'PL-ZZPWH2') && ada('Perangkat Lokasi', 'PL-ZZPWH1'), 'the PC list: the revoked PC stayed or the living one went');
  await page.screenshot({path: OUT + 'hapus_pc.jpg', type: 'jpeg', quality: 80});

  py(`frappe.db.set_value("Perangkat Lokasi", "PL-ZZPWH1", "status", "Dicabut"); frappe.db.commit()`);
  await ke(page, `/desk/spbe/${KODE}`);
  await page.locator('button', {hasText: 'Hapus SPBE beserta datanya'}).first().click();
  await page.waitForSelector('.modal.show input[data-fieldname=yakin]', {timeout: 15000});
  const isi = await page.locator('.modal.show').innerText();
  check(/1 PC/.test(isi) && /1 kunjungan/.test(isi), `the SPBE prompt says "${isi}"`);
  await page.fill('.modal.show input[data-fieldname=yakin]', KODE);
  await page.screenshot({path: OUT + 'hapus_spbe.jpg', type: 'jpeg', quality: 80});
  await page.click('.modal.show .btn-primary');
  await page.waitForURL(/\/spbe(\/view\/list)?(\?|$)/, {timeout: 20000});
  check(!ada('SPBE', KODE) && !ada('Kunjungan SPBE', 'zzpwh-kj2') && !ada('Perangkat Lokasi', 'PL-ZZPWH1'), 'the SPBE or its data stayed');
  await page.context().close();
} catch (e) { fails.push('crash: ' + (e.stack || e)); }
finally {
  py(BERSIH + 'frappe.db.commit()');
  for (const sid of sids) py(`frappe.db.delete("Sessions", {"sid": ${JSON.stringify(sid)}}); frappe.db.commit()`);
  await browser.close();
}
if (fails.length) { console.log(fails.join('\n')); console.log('hapus_desk: GAGAL'); process.exit(1); }
console.log('hapus_desk: lulus');
