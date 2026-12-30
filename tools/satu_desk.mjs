// A filter with one choice isn't shown (Abel 2026-12-28), in real Desk (bpt.localhost:8001; env CRAWL_SITE, BPT_PORT). Needs
// `bench start` and seed_demo's users. For each role it opens every list, report and page with a BPT, SPBE, MOR, company or
// gudang filter and compares the ones on screen with the role's scope (`peran.satu_pilihan`): a one-site operator sees none,
// an owner of a BPT and an SPBE only the site filters that span both, MOR 3 no MOR, Pertamina all. Also: a list opened with
// such a filter in its link still shows it as a clearable filter, Stock Ledger still runs with its company hidden, and the
// CCTV page (its list faked) opens the only SPBE's camera by itself. Read-only. Last line `satu_desk: lulus`.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', SITE = process.env.CRAWL_SITE || 'bpt.localhost';
const py = (code) => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(SITE)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = (user) => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True  # the bench's own session: no OTP on the cloud (replikasi/akun.py)
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
const base = `http://${SITE}:${process.env.BPT_PORT || 8001}`;
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true, args: ['--use-angle=metal',
  ...(process.env.BPT_HOST_IP ? ['--host-resolver-rules=MAP *.localhost ' + process.env.BPT_HOST_IP] : [])]});
// Desk's home drawn and quiet: a route set before that is undone by the home
const tenang = async (page) => { await page.waitForFunction(() => $('.page-container:visible, .desktop-container:visible, .desktop-wrapper:visible').length && !frappe.request.ajax_count, null, {timeout: 60000}); await page.waitForTimeout(700); };
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); }, sids = [];

// [route, {filter: the kind it chooses}]
const DAFTAR = {
  'retest-tabung': {plant_floor: 'BPT'}, 'tabung-lpg': {bpt_terakhir: 'BPT'}, 'alokasi-tabung': {mor: 'MOR'},
  'surat-perintah-kerja': {alokasi: 'Alokasi Tabung', mor: 'MOR'}, 'workstation': {plant_floor: 'Lokasi'}, 'downtime-entry': {bpt_plant_floor: 'Lokasi'},
  'plant-floor': {bpt_mor: 'MOR'}, 'spbe': {mor: 'MOR'}, 'delivery-note': {company: 'Company'}, 'stock-entry': {company: 'Company'},
};
const LAPORAN = {'Rekap Harian': {plant_floor: 'BPT'}, 'Status Stasiun': {plant_floor: 'BPT'}, 'Stock Ledger': {company: 'Company', warehouse: 'Warehouse'}, 'Stock Projected Qty': {company: 'Company', warehouse: 'Warehouse'}};
const HALAMAN = {'data-kendaraan': '.label-spbe', 'kejadian-gate': '.kj-label-spbe', 'dokumen-spa-lo': 'label:has(.f-spbe)', 'laporan-spbe': '.ls-label-spbe'};
// the kinds a role has one of; Pertamina and MOR 3 have several of each site
const PERAN = {
  'operator@sumedang.test': ['Lokasi', 'BPT', 'Company', 'Warehouse', 'Alokasi Tabung', 'MOR'],
  'operator@chunur.test': ['Lokasi', 'BPT', 'SPBE', 'MOR'],
  'pemilik@sumedang.test': ['BPT', 'SPBE', 'MOR', 'Alokasi Tabung'],
  'mor3@contoh.test': ['MOR'],
  'pertamina@contoh.test': [],
};

const antre = Object.entries(PERAN);
async function peran(user, satu) {
  const sid = login(user);
  sids.push(sid);
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}});
  await ctx.addCookies([{name: 'sid', value: sid, url: base}]);
  const page = await ctx.newPage();
  page.on('pageerror', e => fails.push(`${user}: js: ${e.message}`));
  await page.goto(base + '/desk', {waitUntil: 'domcontentloaded'});
  await page.waitForFunction(() => window.frappe?.boot?.user && frappe.app && frappe.router?.current_route !== undefined, null, {timeout: 60000});
  await tenang(page);
  const boot = await page.evaluate(() => ({satu: frappe.boot.bpt_satu, baca: frappe.boot.user.can_read, laporan: Object.keys(frappe.boot.user.all_reports || {}), halaman: Object.keys(frappe.boot.page_info || {})}));
  for (const k of satu) check(k in (boot.satu || {}), `${user}: ${k} not counted as one choice: ${JSON.stringify(boot.satu)}`);
  if (!satu.length) check(!Object.keys(boot.satu).some(k => k !== 'SPBE' && k !== 'Company'), `${user}: ${JSON.stringify(boot.satu)}`);
  const pergi = (r) => page.evaluate(r => frappe.set_route(...r), r);
  const hasil = [];
  const nilai = (di, f, jenis, tampak) => {
    hasil.push(`${di}.${f}=${tampak ? 'tampil' : 'tidak'}`);
    check(tampak === !(jenis in boot.satu), `${user}: ${di}: filter ${f} (${jenis}) ${tampak ? 'shows' : 'is missing'}`);
  };
  const DT = {'retest-tabung': 'Retest Tabung', 'tabung-lpg': 'Tabung LPG', 'alokasi-tabung': 'Alokasi Tabung', 'surat-perintah-kerja': 'Surat Perintah Kerja', workstation: 'Workstation',
    'downtime-entry': 'Downtime Entry', 'plant-floor': 'Plant Floor', spbe: 'SPBE', 'delivery-note': 'Delivery Note', 'stock-entry': 'Stock Entry'};
  for (const [rute, filter] of Object.entries(DAFTAR)) {
    const dt = DT[rute];
    if (!boot.baca.includes(dt)) continue;
    await pergi(['List', dt, 'List']);
    await page.waitForFunction(d => window.cur_list?.doctype === d && cur_list.filter_area?.filter_list && cur_list.page.fields_dict.name?.$wrapper.is(':visible'), dt, {timeout: 40000}).catch(() => fails.push(`${user}: ${dt} never loaded`));
    await page.waitForTimeout(500);
    for (const [f, jenis] of Object.entries(filter)) {
      const ada = await page.evaluate(f => ({std: !!frappe.meta.get_docfield(cur_list.doctype, f)?.in_standard_filter, tampak: !!cur_list.page.fields_dict[f]?.$wrapper?.is(':visible')}), f);
      if (ada.std) nilai(dt, f, jenis, ada.tampak);
    }
  }
  for (const [nama, filter] of Object.entries(LAPORAN)) {
    if (!boot.laporan.includes(nama)) continue;
    await pergi(['query-report', nama]);
    await page.waitForFunction(n => frappe.query_report?.report_name === n && frappe.query_report.filters?.length, nama, {timeout: 40000}).catch(() => fails.push(`${user}: ${nama} never loaded`));
    await page.waitForTimeout(1500);
    for (const [f, jenis] of Object.entries(filter)) nilai(nama, f, jenis, await page.evaluate(f => !!frappe.query_report.get_filter(f)?.$wrapper?.is(':visible'), f));
    if (nama === 'Stock Ledger') {
      const c = await page.evaluate(() => frappe.query_report.get_filter_value('company'));
      check(c, `${user}: Stock Ledger has no company to run with`);
    }
  }
  if (boot.halaman.includes('dasbor-proses')) {
    await pergi(['dasbor-proses']);
    await page.waitForSelector('.bpt-dasbor .kartu', {timeout: 40000}).catch(() => fails.push(`${user}: Dasbor Proses never drew`));
    nilai('Dasbor Proses', 'plant_floor', 'BPT', await page.evaluate(() => $(cur_page.page).find('[data-fieldname="plant_floor"]').is(':visible')));
  }
  for (const [rute, sel] of Object.entries(HALAMAN)) {
    if (!boot.halaman.includes(rute)) continue;
    const selesai = page.waitForResponse(r => /spbe\.data|spbe_laporan\.data|kejadian\.|frappe\.client\.get_list/.test(r.url()), {timeout: 40000}).catch(() => fails.push(`${user}: ${rute} never asked for its data`));
    await pergi([rute]);
    await selesai;
    await page.waitForTimeout(800);
    // the page's own list decides: its real choices, without "Semua"
    const d = await page.evaluate(s => { const l = [...document.querySelectorAll(s)].pop(); return {n: [...l.querySelectorAll('option')].filter(o => o.value).length, tampak: $(l).is(':visible')}; }, sel);
    hasil.push(`${rute}=${d.n}:${d.tampak ? 'tampil' : 'tidak'}`);
    check(d.tampak === d.n > 1, `${user}: ${rute}: ${d.n} SPBE, filter ${d.tampak ? 'shows' : 'hidden'}`);
  }
  if (user === 'operator@sumedang.test') {  // a link's filter on a field that isn't there: a filter the user can see and clear
    await page.evaluate(() => { frappe.route_options = {plant_floor: 'PT Tidak Ada'}; frappe.set_route('List', 'Retest Tabung', 'List'); });
    await page.waitForFunction(() => cur_list?.doctype === 'Retest Tabung' && cur_list.filter_area.filter_list.get_filters().some(f => f[1] === 'plant_floor'), null, {timeout: 20000})
      .catch(() => fails.push('a linked filter is not in the filter list'));
  }
  console.log(user, JSON.stringify(boot.satu), '\n  ' + hasil.join(' '));
  await ctx.close();
}
// three roles at a time
await Promise.all([1, 2, 3].map(async () => { while (antre.length) await peran(...antre.shift()); }));

{  // CCTV Gate: one SPBE is picked by itself, two are chosen from the filter
  for (const n of [1, 2]) {
    const sid = login('mor3@contoh.test');
    sids.push(sid);
    const ctx = await browser.newContext({viewport: {width: 1440, height: 900}});
    await ctx.addCookies([{name: 'sid', value: sid, url: base}]);
    const page = await ctx.newPage();
    await page.route(/bpt\.cctv\.daftar/, r => r.fulfill({json: {message: ['UJA', 'UJB'].slice(0, n).map(k => ({kode: k, nama: 'SPBE ' + k, kamera: ['gate'], pc: {status: 'tidak-ada'}}))}}));
    await page.goto(base + '/desk', {waitUntil: 'domcontentloaded'});
    await page.waitForFunction(() => window.frappe?.boot?.user && frappe.app, null, {timeout: 60000});
    await tenang(page);
    if (!(await page.evaluate(() => !!frappe.boot.page_info?.['cctv-gate']))) { console.log('cctv-gate: not on this site, skipped'); await ctx.close(); break; }
    await page.evaluate(() => { frappe.boot.bpt_cctv = true; frappe.set_route('cctv-gate'); });
    await page.waitForSelector('.bpt-cctv .c-spbe option[value="UJA"]', {state: 'attached', timeout: 30000}).catch(() => fails.push('cctv: list never loaded'));
    const c = await page.evaluate(() => ({tampak: $('.bpt-cctv .c-filter').is(':visible'), pilih: $('.bpt-cctv .c-spbe').val(), teks: $('.bpt-cctv .c-status').text()}));
    check(c.tampak === n > 1 && c.pilih === (n > 1 ? '' : 'UJA') && (n > 1 || /PC SPBE/.test(c.teks)), `cctv with ${n}: ${JSON.stringify(c)}`);
    await ctx.close();
  }
}
for (const s of sids) py(`from frappe.sessions import delete_session\ndelete_session(${JSON.stringify(s)}); frappe.db.commit(); print(1)`);
await browser.close();
for (const f of fails) console.log('FAIL', f);
console.log(fails.length ? 'satu_desk: GAGAL' : 'satu_desk: lulus');
process.exit(fails.length ? 1 : 0);
