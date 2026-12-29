// Dokumen SPA/LO in real Desk on bpt.localhost:8001 (SPA/LO from the cloud, Task 2; env CRAWL_SITE names another tunggal site, BPT_PORT another port).
// Needs `bench start` and seed_demo's users, plus a gate row linked to PT Chunur's Plant Floor with companies (run once:
// `bench --site bpt.localhost execute bpt.spbe.isi_uji --kwargs "{'kode': 'SPBE-UJI-TPM', 'mor': 'MOR 3'}"`).
// As mor3 (the only writer with System Manager, Abel 2026-12-16): open /desk/dokumen-spa-lo, Buat an LO for the Chunur SPBE through the dialog, see it
// listed, Batalkan it with a reason, see it "Batal"; no raw code (OPEN, IN_USE, LPG_3KG, CYL...) on the page, and none on
// Desk's /desk/dokumen-spbe list and form. mor3's SPBE select must not offer a MOR 1 SPBE. Then (2026-12-22) Import Excel
// of a generated xlsx, the search box and Lengkapi of the draft (`imporAlur`). Fails on any dialog, JS error
// or HTTP 4xx/5xx. Last line `dokumen_desk: lulus`. Stills to out/dokumen_*.jpg.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = new URL('out/', import.meta.url).pathname;
const PORT = process.env.BPT_PORT || 8001, SITE = process.env.CRAWL_SITE || 'bpt.localhost';  // a mode tunggal site with seed_demo's users
const py = (site, code) => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(site)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = (site, user) => py(site, `from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True  # the bench's own session: no OTP on the cloud (replikasi/akun.py)
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
const exe = process.env.BPT_CHROME || undefined;
mkdirSync(OUT, {recursive: true});
// BPT_HOST_IP (opt-in): *.localhost resolved to that address (tools.md), Host headers and cookies unchanged
const browser = await chromium.launch({executablePath: exe, headless: true, args: ['--use-angle=metal',
  ...(process.env.BPT_HOST_IP ? ['--host-resolver-rules=MAP *.localhost ' + process.env.BPT_HOST_IP] : [])]});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); }, sids = [];

// every dialog Frappe would show is recorded
const JAGA = `(() => { if (window.__dialog) return; window.__dialog = [];
  for (const n of ['msgprint', 'throw']) { const o = frappe[n]; frappe[n] = function (...a) { window.__dialog.push(String(a[0]?.message || a[0] || '')); return o.apply(this, a); }; } })()`;

async function open(site, user, path, {izin4xx = false} = {}) {
  const sid = login(site, user);
  sids.push([site, sid]);
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}});
  const page = await ctx.newPage();
  // a loaded dev machine can take over 30 s for a cold /app: KENDARAAN_NAV_MS raises the navigation timeout
  page.setDefaultNavigationTimeout(Number(process.env.KENDARAAN_NAV_MS) || 30000);
  page.errs = [];
  page.on('pageerror', e => page.errs.push('js: ' + e.message));
  page.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource|Unauthorized|403|404/.test(m.text()) && page.errs.push('console: ' + m.text()));
  page.on('response', r => r.status() >= 400 && !(izin4xx && r.status() < 500) && !/socket\.io/.test(r.url()) && page.errs.push(`http ${r.status()} ${r.url()}`));
  const base = `http://${site}:${PORT}`;
  await page.goto(`${base}/app?sid=${sid}`);
  await page.goto(base + path);
  await page.waitForFunction(() => window.frappe?.csrf_token && window.frappe?.boot, null, {timeout: 30000});
  await page.evaluate(JAGA);
  return page;
}
const tutup = async (page, siapa) => {
  const dialog = await page.evaluate(() => window.__dialog || []);
  check(!dialog.length, `${siapa}: a dialog: ${dialog.join(' | ').slice(0, 200)}`);
  check(!page.errs.length, `${siapa}: ${page.errs.join(' | ').slice(0, 400)}`);
  await page.context().close();
};
const RAW = /\b(OPEN|IN_USE|CONSUMED|CANCELLED|LPG_[A-Z0-9_]+|CYL|SKID_TANK|AGENT_TRUCK|TRANSPORTER)\b/;
const SPBE_UJI = process.env.DOKUMEN_SPBE || 'SPBE-UJI-TPM';
const teks = page => page.evaluate(() => document.body.innerText);

// Pertamina pusat and the SPBE's owner only view (Abel 2026-12-16): the list, no Buat, Ubah or Batalkan
async function lihat(user, siapa) {
  const page = await open(SITE, user, '/desk/dokumen-spa-lo');
  await page.waitForSelector('.bpt-dokumen tr .nomor', {timeout: 30000}).catch(() => fails.push(`${siapa}: no document listed`));
  await page.waitForTimeout(1000);
  check(!(await page.$('.bpt-dokumen .fio-toolbar .buat:visible')), `${siapa}: offered Buat`);
  check(!(await page.$('.bpt-dokumen button:text-is("Ubah")')), `${siapa}: offered Ubah`);
  check(!(await page.$('.bpt-dokumen button:text-is("Batalkan")')), `${siapa}: offered Batalkan`);
  check(!RAW.test(await teks(page)), `${siapa}: a raw code on the page: ${RAW.exec(await teks(page))}`);
  await page.screenshot({path: OUT + `dokumen_${siapa}_lihat.jpg`, type: 'jpeg', quality: 85});
  await tutup(page, siapa);
}

async function alur(user, siapa) {
  const page = await open(SITE, user, '/desk/dokumen-spa-lo');
  await page.waitForSelector('.bpt-dokumen .f-spbe option:nth-child(2)', {state: 'attached', timeout: 30000});
  const opsi = await page.$$eval('.bpt-dokumen .f-spbe option', o => o.map(x => x.value));
  check(opsi.includes(SPBE_UJI), `${siapa}: the SPBE select lacks ${SPBE_UJI}: ${opsi}`);
  if (siapa === 'mor3') check(!opsi.includes('SPBE-UJI1'), 'mor3 is offered a MOR 1 SPBE: ' + opsi);
  const nomor = `LO/PW/${siapa}/${Date.now()}`;
  await page.click('.bpt-dokumen .fio-toolbar .buat');
  await page.waitForSelector('.modal.show select[data-fieldname=spbe]');
  await page.selectOption('.modal.show select[data-fieldname=spbe]', SPBE_UJI);
  await page.waitForFunction(() => document.querySelectorAll('.modal.show select[data-fieldname=company_id] option').length > 0, null, {timeout: 10000});
  await page.fill('.modal.show input[data-fieldname=number]', nomor);
  await page.fill('.modal.show input[data-fieldname=qty]', '120');
  await page.press('.modal.show input[data-fieldname=qty]', 'Tab');
  await page.waitForTimeout(500);
  const jumlah = await page.inputValue('.modal.show input[data-fieldname=qty]');
  check(jumlah === '120', `${siapa}: the quantity box shows "${jumlah}", not "120"`);
  await page.screenshot({path: OUT + `dokumen_${siapa}_buat.jpg`, type: 'jpeg', quality: 85});
  await page.click('.modal.show .btn-primary');
  const baris = `.bpt-dokumen tr:has(.nomor[data-nomor="${nomor}"])`;
  await page.waitForSelector(baris, {timeout: 15000}).catch(() => fails.push(`${siapa}: the new LO ${nomor} is not listed`));
  check(/Belum dipakai/.test((await page.textContent(baris).catch(() => '')) || ''), `${siapa}: the new LO is not "Belum dipakai"`);
  check(!RAW.test(await teks(page)), `${siapa}: a raw code on the page: ${RAW.exec(await teks(page))}`);
  if (siapa === 'mor3') {
    // Jumlah is optional (Abel 2026-12-16): an LO without one is listed with "–" as its quantity
    const tanpa = `${nomor}/TANPA`;
    await page.click('.bpt-dokumen .fio-toolbar .buat');
    await page.waitForSelector('.modal.show select[data-fieldname=spbe]');
    await page.selectOption('.modal.show select[data-fieldname=spbe]', SPBE_UJI);
    await page.waitForFunction(() => document.querySelectorAll('.modal.show select[data-fieldname=company_id] option').length > 0, null, {timeout: 10000});
    await page.fill('.modal.show input[data-fieldname=number]', tanpa);
    await page.click('.modal.show .btn-primary');
    const bt = `.bpt-dokumen tr:has(.nomor[data-nomor="${tanpa}"])`;
    await page.waitForSelector(bt, {timeout: 15000}).catch(() => fails.push(`mor3: the LO without a quantity ${tanpa} is not listed`));
    check(/–/.test((await page.textContent(bt).catch(() => '')) || ''), 'mor3: the LO without a quantity does not show "–"');
  }
  // Ubah: a too-short reason shows the inline error and stays open; a good one changes the quantity and the Riwayat shows it
  await page.click(`${baris} button:text-is("Ubah")`);
  await page.fill('.modal.show input[data-fieldname=qty]', '150');
  await page.fill('.modal.show textarea', 'aa');
  await page.click('.modal.show .btn-primary');
  await page.waitForSelector('.modal.show .galat:has-text("minimal 2 karakter")', {timeout: 5000}).catch(() => fails.push(`${siapa}: no inline error for a short reason`));
  await page.fill('.modal.show textarea', 'Salah ketik jumlah tabung');
  await page.click('.modal.show .btn-primary');
  await page.waitForFunction(n => [...document.querySelectorAll('.bpt-dokumen tr')].some(r => r.innerText.includes(n) && /150/.test(r.innerText)), nomor, {timeout: 15000})
    .catch(() => fails.push(`${siapa}: the edited quantity 150 is not listed`));
  await page.click(`${baris} button:text-is("Riwayat")`);
  await page.waitForSelector('.modal.show :text("Jumlah: 120 → 150")', {timeout: 10000}).catch(() => fails.push(`${siapa}: the Riwayat lacks "Jumlah: 120 → 150"`));
  check(await page.$eval('.modal.show', m => /Salah ketik jumlah tabung/.test(m.innerText)), `${siapa}: the Riwayat lacks the reason`);
  await page.screenshot({path: OUT + `dokumen_${siapa}_riwayat.jpg`, type: 'jpeg', quality: 85});
  await page.click('.modal.show .btn-modal-close');
  await page.waitForSelector('.modal.show', {state: 'detached', timeout: 5000}).catch(() => fails.push(`${siapa}: the Riwayat dialog did not close`));
  // Ubah the vehicle (the dialog preselects the document's own company; its vehicles are the select's options): the plate and a history row follow
  await page.click(`${baris} button:text-is("Ubah")`);
  await page.waitForFunction(() => document.querySelectorAll('.modal.show select[data-fieldname=company_id] option').length > 0, null, {timeout: 10000});
  const kend = await page.$$eval('.modal.show select[data-fieldname=vehicle_id] option', o => o.map(x => [x.value, x.textContent]).filter(x => x[0]));
  check(kend.length > 0, `${siapa}: the Ubah dialog offers no vehicle for the PT`);
  if (kend.length) {
    await page.selectOption('.modal.show select[data-fieldname=vehicle_id]', kend[0][0]);
    await page.fill('.modal.show textarea', 'Kendaraan belum diisi tadi');
    await page.click('.modal.show .btn-primary');
    await page.waitForFunction(([n, plat]) => [...document.querySelectorAll('.bpt-dokumen tr')].some(r => r.innerText.includes(n) && r.innerText.includes(plat)), [nomor, kend[0][1]], {timeout: 15000})
      .catch(() => fails.push(`${siapa}: the plate ${kend[0][1]} is not listed after Ubah`));
    await page.click(`${baris} button:text-is("Riwayat")`);
    await page.waitForSelector(`.modal.show :text("Plat: - → ${kend[0][1]}")`, {timeout: 10000}).catch(() => fails.push(`${siapa}: the Riwayat lacks the plate change`));
    await page.click('.modal.show .btn-modal-close');
    await page.waitForSelector('.modal.show', {state: 'detached', timeout: 5000}).catch(() => {});
  }
  await page.click(`${baris} button:text-is("Batalkan")`);
  await page.fill('.modal.show textarea', 'Uji Playwright, salah ketik');
  await page.click('.modal.show .btn-primary');
  await page.waitForSelector(`${baris} .fio-status:text-is("Batal")`, {timeout: 15000}).catch(() => fails.push(`${siapa}: the LO did not turn Batal`));
  check(await page.$$eval(`${baris} button`, b => b.every(x => x.textContent === 'Riwayat')), `${siapa}: a cancelled LO still has an action besides Riwayat`);
  await page.screenshot({path: OUT + `dokumen_${siapa}.jpg`, type: 'jpeg', quality: 85});
  const nama = await page.evaluate(n => frappe.call({method: 'frappe.client.get_value', args: {doctype: 'Dokumen SPBE', filters: {number: n}, fieldname: 'name'}, type: 'POST'}).then(r => r.message.name), nomor);
  await tutup(page, siapa);
  return nama;
}

// Import Excel (Abel 2026-12-22): a small xlsx made here with the bench's openpyxl, one complete LO (a company of the
// SPBE's MOR by its code) and one with an unknown company; the preview counts them, the import stores one ready and one
// "Belum lengkap", the search box finds the draft, Lengkapi picks a company and the draft turns Belum dipakai; both are
// cancelled at the end through `batal`
async function imporAlur(user, siapa) {
  const stamp = Date.now(), siap = `IMP/PW/${stamp}/1`, draf = `IMP/PW/${stamp}/2`, berkas = OUT + `dokumen_impor_${stamp}.xlsx`;
  const nama = py(SITE, `import datetime, openpyxl
from bpt.dokumen_spbe import _master
pt = _master(${JSON.stringify(SPBE_UJI)})[0]
kode = [x.code for x in pt if x.code]
pt = [x for x in pt if kode.count(x.code) == 1]  # a code two test companies share is ambiguous, so never Siap
assert pt, "no active Master SPBE company with a code of its own in the SPBE's MOR: run bpt.spbe.isi_uji first (header)"
wb = openpyxl.Workbook(); ws = wb.active
ws.append(["No. SPA/LO", "Tipe", "Sold-to Party", "Material", "Qty", "Berlaku Dari", "Kadaluarsa"])
d0 = datetime.date.today(); d1 = d0 + datetime.timedelta(days=3)
ws.append([${JSON.stringify(siap)}, "LO", pt[0].code, "LPG 3 kg", 100, d0, d1])
ws.append([${JSON.stringify(draf)}, "LO", "PT Tidak Dikenal Uji", "LPG 3 kg", 50, d0, d1])
wb.save(${JSON.stringify(berkas)}); print(pt[0].nama)`);
  const page = await open(SITE, user, '/desk/dokumen-spa-lo');
  await page.waitForSelector('.bpt-dokumen .fio-toolbar .impor', {timeout: 30000}).catch(() => fails.push(`${siapa}: no Import Excel button`));
  await page.click('.bpt-dokumen .fio-toolbar .impor');
  await page.waitForSelector('.modal.show.bpt-dok-impor input[type=file]');
  if (await page.$('.modal.show.bpt-dok-impor select[data-fieldname=spbe]:not([disabled])'))
    await page.selectOption('.modal.show.bpt-dok-impor select[data-fieldname=spbe]', SPBE_UJI);
  const [unduhan] = await Promise.all([page.waitForEvent('download', {timeout: 15000}).catch(() => null), page.click('.modal.show.bpt-dok-impor .template')]);
  check(unduhan?.suggestedFilename() === 'Template-Import-SPA-LO.xlsx' && !(await unduhan.failure()), `${siapa}: Unduh template gave no file`);
  await page.screenshot({path: OUT + `dokumen_${siapa}_template.jpg`, type: 'jpeg', quality: 85});
  await page.setInputFiles('.modal.show.bpt-dok-impor input[type=file]', berkas);
  await page.waitForFunction(() => /Siap: 1/.test(document.querySelector('.modal.show .bpt-dok-jumlah')?.innerText || ''), null, {timeout: 20000})
    .catch(() => fails.push(`${siapa}: the import preview does not count one Siap row`));
  const jumlah = await page.textContent('.modal.show .bpt-dok-jumlah').catch(() => '');
  check(/Belum lengkap: 1/.test(jumlah || ''), `${siapa}: the preview counts ${jumlah}`);
  check((await page.$$('.modal.show .bpt-dok-peta select')).length >= 7, `${siapa}: the preview shows no column mapping`);
  check(!RAW.test(await page.textContent('.modal.show')), `${siapa}: a raw code in the import dialog`);
  await page.screenshot({path: OUT + `dokumen_${siapa}_impor.jpg`, type: 'jpeg', quality: 85});
  await page.click('.modal.show .btn-primary');
  await page.waitForSelector('.modal.show :text("Import selesai.")', {timeout: 20000}).catch(() => fails.push(`${siapa}: the import gave no result`));
  const hasil = await page.textContent('.modal.show .bpt-dok-jumlah').catch(() => '');
  check(/Dibuat: 1/.test(hasil || '') && /Belum lengkap: 1/.test(hasil || ''), `${siapa}: the import result reads ${hasil}`);
  await page.click('.modal.show .btn-primary');  // Tutup
  await page.waitForSelector('.modal.show', {state: 'detached', timeout: 5000}).catch(() => {});
  // the search box finds the draft by its number; its row says why it is not at the gate yet
  await page.fill('.bpt-dokumen .f-cari', draf);
  const bd = `.bpt-dokumen tr:has(.nomor[data-nomor="${draf}"])`;
  await page.waitForSelector(bd, {timeout: 15000}).catch(() => fails.push(`${siapa}: the search does not find the draft ${draf}`));
  // both rows show before the debounced search lands: wait for the other one to leave
  await page.waitForSelector(`.bpt-dokumen tr:has(.nomor[data-nomor="${siap}"])`, {state: 'detached', timeout: 15000})
    .catch(() => fails.push(`${siapa}: the search for the draft also lists ${siap}`));
  check(/Belum lengkap/.test((await page.textContent(bd).catch(() => '')) || ''), `${siapa}: the draft is not marked Belum lengkap`);
  check(/Isi Perusahaan/.test((await page.textContent(bd).catch(() => '')) || ''), `${siapa}: the draft does not say to fill Perusahaan`);
  await page.click(`${bd} button:text-is("Lengkapi")`).catch(() => fails.push(`${siapa}: the draft has no Lengkapi`));
  await page.waitForFunction(() => [...document.querySelectorAll('.modal.show select[data-fieldname=company_id] option')].some(o => o.value), null, {timeout: 10000})
    .catch(() => fails.push(`${siapa}: Lengkapi offers no company`));
  const pt = await page.$$eval('.modal.show select[data-fieldname=company_id] option', o => o.map(x => x.value).filter(Boolean));
  if (pt.length) await page.selectOption('.modal.show select[data-fieldname=company_id]', pt[0]);
  await page.screenshot({path: OUT + `dokumen_${siapa}_lengkapi.jpg`, type: 'jpeg', quality: 85});
  await page.click('.modal.show .btn-primary');
  await page.waitForFunction(s => { const r = document.querySelector(s); return r && !/Belum lengkap/.test(r.innerText) && /Belum dipakai/.test(r.innerText); }, bd, {timeout: 15000})
    .catch(() => fails.push(`${siapa}: the draft is still Belum lengkap after Lengkapi`));
  for (const n of [siap, draf]) {
    const ok = await page.evaluate(n => frappe.call({method: 'frappe.client.get_value', args: {doctype: 'Dokumen SPBE', filters: {number: n}, fieldname: 'name'}, type: 'POST'})
      .then(r => frappe.call({method: 'bpt.dokumen_spbe.batal', args: {name: r.message.name, alasan: 'Uji Playwright import'}, type: 'POST'})).then(() => true, () => false), n);
    check(ok, `${siapa}: ${n} could not be cancelled`);
  }
  check(!!nama, `${siapa}: no company for the sample file`);
  await tutup(page, siapa + ' impor');
}

// one SPBE tile (2026-12-25; Dokumen SPA LO had its own): it opens SPBE Live, whose sidebar leads to SPA/LO
async function ikon(user, siapa, ada) {
  const page = await open(SITE, user, '/desk');
  const tile = '.desktop-icon[data-id="SPBE"]';
  await page.waitForSelector('.icons, .desktop-container', {timeout: 30000}).catch(() => {});
  await page.waitForTimeout(1500);
  const el = await page.$(tile);
  check(!!el === ada, `${siapa}: the SPBE tile ${ada ? 'is missing' : 'shows'}`);
  check(!(await page.$('[data-id="Dokumen SPA LO"]')), `${siapa}: the old Dokumen SPA LO tile shows`);
  if (el && ada) {
    await page.screenshot({path: OUT + `dokumen_beranda_${siapa}.jpg`, type: "jpeg", quality: 85});
    await el.click();
    await page.waitForURL(/\/desk\/spbe-live/, {timeout: 15000}).catch(() => fails.push(`${siapa}: the tile opened ${page.url()}`));
    await page.click('.body-sidebar .item-anchor[href*="dokumen-spa-lo"]', {timeout: 15000}).catch(() => fails.push(`${siapa}: no SPA/LO beside SPBE Live`));
    await page.waitForURL(/\/desk\/dokumen-spa-lo/, {timeout: 15000}).catch(() => fails.push(`${siapa}: SPA/LO opened ${page.url()}`));
    await page.screenshot({path: OUT + `dokumen_ikon_${siapa}.jpg`, type: 'jpeg', quality: 85});
  }
  await tutup(page, siapa + ' ikon');
}

// Master SPBE's sidebar (Abel 2026-12-17): Dokumen SPA/LO, then the master-spbe page's three tabs as their own items;
// each opens its tab, titles the page and is the one marked active
async function master(user, siapa) {
  const page = await open(SITE, user, '/desk/dokumen-spa-lo');
  await page.waitForSelector('.item-anchor[href*="master-spbe?tab=awak"]', {timeout: 30000}).catch(() => fails.push(`${siapa}: no AMT item in the sidebar`));
  for (const [tab, judul] of [['perusahaan', 'Transportir & Agen'], ['kendaraan', 'Kendaraan'], ['awak', 'AMT']]) {
    await page.click(`.item-anchor[href*="master-spbe?tab=${tab}"]`);
    await page.waitForURL(new RegExp(`master-spbe\\?tab=${tab}`), {timeout: 15000}).catch(() => fails.push(`${siapa}: ${judul} opened ${page.url()}`));
    // Desk's head shows the breadcrumb "Data SPBE"; set_title names the list in the browser tab
    await page.waitForFunction(j => document.title.startsWith(j), judul, {timeout: 10000})
      .catch(async () => fails.push(`${siapa}: the ${judul} tab is titled "${await page.title()}"`));
    await page.waitForTimeout(300);
    const aktif = await page.$$eval('.active-sidebar .item-anchor', a => a.map(x => x.getAttribute('href')));
    check(aktif.length === 1 && aktif[0].endsWith(`tab=${tab}`), `${siapa}: active sidebar items on ${judul}: ${aktif}`);
    await page.screenshot({path: OUT + `master_${tab}_${siapa}.jpg`, type: 'jpeg', quality: 85});
  }
  await tutup(page, siapa + ' master');
}

try {
  await master('mor3@contoh.test', 'mor3');
  await ikon('pertamina@contoh.test', 'pertamina', true);
  await ikon('operator@chunur.test', 'operator.cnr', true);
  await ikon('pemilik@mebidangro.test', 'pemilik.mbd', false);
  const nama = await alur('mor3@contoh.test', 'mor3');
  await imporAlur('mor3@contoh.test', 'mor3');
  await lihat('pertamina@contoh.test', 'pertamina');
  await lihat(process.env.DOKUMEN_OWNER || 'pemilik@sumedang.test', 'pemilik');
  // Desk's own list and form of the document: labels, not codes
  const page = await open(SITE, 'pertamina@contoh.test', '/desk/dokumen-spbe');
  await page.waitForSelector('.list-row', {timeout: 30000});
  await page.waitForTimeout(1500);
  check(!RAW.test(await teks(page)), 'Desk list: a raw code: ' + RAW.exec(await teks(page)));
  await page.screenshot({path: OUT + 'dokumen_desk_lista.jpg', type: 'jpeg', quality: 85});
  await page.goto(`http://${SITE}:${PORT}/desk/dokumen-spbe/${nama}`);
  await page.waitForSelector('.form-layout', {timeout: 30000});
  await page.waitForTimeout(1500);
  check(!RAW.test(await teks(page)), 'Desk form: a raw code: ' + RAW.exec(await teks(page)));
  await page.screenshot({path: OUT + 'dokumen_desk_form.jpg', type: 'jpeg', quality: 85});
  await tutup(page, 'Desk');
} catch (e) { fails.push('crash: ' + (e.stack || e)); }
finally {
  for (const [site, sid] of sids) py(site, `frappe.db.delete("Sessions", {"sid": ${JSON.stringify(sid)}}); frappe.db.commit()`);
  await browser.close();
}
if (fails.length) { console.log(fails.join('\n')); console.log('dokumen_desk: GAGAL'); process.exit(1); }
console.log('dokumen_desk: lulus');
