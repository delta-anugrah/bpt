// Pantau SPBE in real Desk (bpt.localhost:8001; env CRAWL_SITE another tunggal site, BPT_PORT another port, BPT_BENCH the bench).
// Needs `bench start` (web and socketio) and seed_demo's users. The rows come from `bpt.kejadian.isi_uji` (yesterday) and
// `bpt.spbe.isi_uji` (today's visit) on SPBE-UJI3, a test SPBE only: it deletes that SPBE's gate events first; the rows stay.
//   Administrator: opens on today; the day buttons; six cards that open their tab with the server's figures; every tab against
//     `daftar`; sort both ways over the pages, search, a filter from page 2, no match, Hapus saringan; a flag opens its tab
//     filtered; a truck's dialog, its gate event, Esc and the focus; an empty day; malformed values in the URL; refresh, Back;
//     a failed read is one line with Coba lagi; stored HTML is text; a new event shows within 5 s; the download menu.
//   mor3 and operator CNR: no menu item, the page and both methods refused.
//   Both themes at 1440, 820 (the gate's tablet) and 390 px, every tab: no sideways scroll, equal insets, no browser
//     calendar; stills to out/pantau-*.png (env PANTAU_OUT another folder).
// Fails on any dialog, JS or console error, or HTTP 4xx/5xx. Last line `pantau_desk: lulus`.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = process.env.PANTAU_OUT || new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'bpt.localhost', WEB = `http://${SITE}:${process.env.BPT_PORT || 8001}`, UJI = 'SPBE-UJI3';
const TAB = ['waktu', 'periksa', 'tanpa', 'data', 'pakai', 'alat'];
const py = code => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(SITE)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = user => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
const isiUji = (baru = 0) => JSON.parse(py(`import json
from bpt import kejadian
frappe.set_user("Administrator"); print(json.dumps(kejadian.isi_uji("${UJI}", baru=${baru})))`));
// this test clicks faster than a person: the call limit (pantau.BATAS a minute) starts again
const lega = () => py('frappe.cache.delete(frappe.cache.make_key("bpt_pantau:Administrator"))\nprint(1)');
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true});
const fails = [], sids = [];
const check = (ok, what) => { if (!ok) { fails.push(what); console.log('GAGAL ' + what); } };
const sama = (a, b, what) => check(JSON.stringify(a) === JSON.stringify(b), `${what}: ${JSON.stringify(a)}, not ${JSON.stringify(b)}`);

async function buka(user, path, {lebar = 1440, tema = 'light'} = {}) {
  const sid = login(user);
  sids.push(sid);
  const ctx = await browser.newContext({viewport: {width: lebar, height: 900}, ...(lebar < 1000 ? {hasTouch: true, isMobile: true} : {})});
  await ctx.addCookies([{name: 'sid', value: sid, url: WEB}]);
  const p = await ctx.newPage();
  p.setDefaultTimeout(20000); p.setDefaultNavigationTimeout(Number(process.env.DESK_NAV_MS) || 60000);
  p.errs = []; p.boleh = null;  // `boleh`: a failure this test makes on purpose
  p.on('pageerror', e => p.errs.push('js: ' + e.message));
  p.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource/.test(m.text()) && p.errs.push('console: ' + m.text()));
  p.on('response', r => r.status() >= 400 && !/socket\.io/.test(r.url()) && !p.boleh?.test(r.url()) && p.errs.push(`http ${r.status()} ${r.url()}`));
  await p.addInitScript(() => { try { localStorage.setItem('bpt_panduan', 'x'); } catch (e) {} });
  await p.goto(WEB + path);
  await p.waitForFunction(() => window.frappe?.csrf_token && frappe.boot?.user);
  await p.evaluate(t => {
    document.documentElement.setAttribute('data-theme', t);
    window.__dialog = [];
    for (const n of ['msgprint', 'throw']) { const o = frappe[n]; frappe[n] = function (...a) { window.__dialog.push(String(a[0]?.message || a[0] || '')); return o.apply(this, a); }; }
  }, tema);
  return p;
}
const tutup = async (p, siapa) => {
  const d = await p.evaluate(() => window.__dialog || []);
  check(!d.length, `${siapa}: a dialog: ${d.join(' | ').slice(0, 200)}`);
  check(!p.errs.length, `${siapa}: ${p.errs.join(' | ').slice(0, 500)}`);
  await p.context().close();
};
const AKTIF = '.bpt-pantau .kj-lembar:not([hidden])';
const siap = p => p.waitForTimeout(350).then(() => p.waitForFunction(() => {  // past the search box's debounce
  const r = document.querySelector('.bpt-pantau');
  return r && !r.querySelector('.pt-kartu .bpt-memuat, .kj-lembar:not([hidden]) .bpt-memuat') && r.querySelectorAll('.pt-ubin').length === 6
    && r.querySelector('.kj-lembar:not([hidden]) :is(.fio-tabel, .kj-tabel .fio-kosong)') && !frappe.request.ajax_count;
}, null, {timeout: 60000})).then(() => p.waitForTimeout(150));
const minta = (p, method, args) => p.evaluate(([m, a]) => frappe.xcall('bpt.pantau.' + m, a, 'GET'), [method, args]);
const keadaan = p => p.evaluate(() => {
  const q = new URLSearchParams(location.search);
  return {tab: document.querySelector('.bpt-pantau .fio-tab .aktif')?.dataset.tab, tanggal: frappe.datetime.user_to_str(document.querySelector('.bpt-pantau .pt-tgl input').value),
    spbe: document.querySelector('.bpt-pantau .pt-spbe').value, url: ['spbe', 'tanggal', 'tab'].map(k => q.get(k))};
});
const kolom = (p, judul) => p.evaluate(([a, j]) => {
  const t = document.querySelector(a + ' .kj-tabel table');
  if (!t) return [];
  const i = [...t.querySelectorAll('th')].findIndex(h => h.textContent.trim() === j);
  return [...t.tBodies[0].rows].map(r => r.cells[i].innerText.trim().split('\n')[0]);  // the plate's cell also names its company
}, [AKTIF, judul]);
const kaki = p => p.locator(AKTIF + ' .fio-kaki span').first().innerText();
const tambah = (hari, n) => new Date(Date.parse(hari + 'T00:00:00Z') + n * 864e5).toISOString().slice(0, 10);
const alamat = (tanggal, tab = 'waktu', spbe = UJI) => `/desk/pantau-spbe?spbe=${spbe}&tanggal=${tanggal}&tab=${tab}`;
const keTab = async (p, t) => { await p.click(`.bpt-pantau [data-tab="${t}"]`); await siap(p); };
// a control's text starts as far from its left edge as its icon ends from the right one
const inset = p => p.evaluate(a => {
  const salah = [], kanan = c => parseFloat(c.backgroundPositionX.match(/calc\(100% - ([\d.]+)px\)/)?.[1] ?? 'NaN');
  for (const i of document.querySelectorAll('.bpt-pantau .kj-saring input')) {
    const c = getComputedStyle(i);
    if (i.type === 'date') salah.push('a browser calendar');
    if (!(Math.abs(parseFloat(c.paddingLeft) - kanan(c)) <= 1)) salah.push(`date ${c.paddingLeft} / ${c.backgroundPositionX}`);
  }
  for (const s of document.querySelectorAll(`${a} select, .bpt-pantau .kj-saring select`)) {
    if (!s.offsetParent) continue;
    const c = getComputedStyle(s);
    if (!(Math.abs(parseFloat(c.paddingLeft) - kanan(c) - 4) <= 1)) salah.push(`select ${c.paddingLeft} / ${c.backgroundPositionX}`);  // 4: the chevron's own air
  }
  return salah;
}, AKTIF);

try {
  const {kemarin} = isiUji(), hariIni = tambah(kemarin, 1);
  py(`from bpt import spbe
frappe.set_user("Administrator"); spbe.isi_uji("${UJI}", "MOR 3")`);

  // ---- Administrator: today, and moving between days
  let p = await buka('Administrator', '/desk/pantau-spbe');
  await siap(p);
  let k = await keadaan(p);
  sama([k.tab, k.tanggal, k.url], ['waktu', hariIni, [k.spbe, hariIni, 'waktu']], 'it opens on today');
  check(await p.evaluate(() => frappe.boot.workspace_sidebar_item.developer.items.some(i => i.link_to === 'pantau-spbe')), 'no item in the Developer menu');
  await p.selectOption('.bpt-pantau .pt-spbe', UJI); await siap(p);
  check(await p.locator('.kj-cepat [data-geser="1"]').isDisabled(), 'Berikutnya on today');
  await p.click('.bpt-pantau .kj-cepat [data-geser="-1"]'); await siap(p);
  k = await keadaan(p);
  sama([k.tanggal, k.url[1], await p.locator('.pt-langsung').isVisible()], [kemarin, kemarin, false], 'Sebelumnya');
  await p.click('.bpt-pantau .kj-cepat [data-geser="1"]'); await siap(p);
  sama((await keadaan(p)).tanggal, hariIni, 'Berikutnya');
  await p.fill('.bpt-pantau .pt-tgl input', kemarin.split('-').reverse().join('-'));
  await p.press('.bpt-pantau .pt-tgl input', 'Tab'); await siap(p);
  sama((await keadaan(p)).url[1], kemarin, 'a date typed by hand');

  // ---- the cards and the tabs against the server
  const r = await minta(p, 'ringkasan', {spbe: UJI, tanggal: kemarin});
  sama(await p.$$eval('.pt-ubin', u => u.map(x => x.dataset.kartu)), r.kartu.map(x => x.kunci), 'the cards');
  for (const x of r.kartu) {
    const u = p.locator(`.pt-ubin[data-kartu="${x.kunci}"]`), teks = await u.innerText();
    check(teks.includes(x.nilai === null ? 'Belum ada data' : x.nilai.toLocaleString('id-ID')), `card ${x.kunci}: ${teks}`);
    await u.click(); await siap(p);
    sama((await keadaan(p)).tab, x.bagian, `card ${x.kunci} opens its tab`);
  }
  await p.goBack(); await siap(p);
  sama((await keadaan(p)).tanggal, kemarin, 'Back keeps the day');
  for (const t of TAB) {
    lega();
    await keTab(p, t);
    const d = await minta(p, 'daftar', {bagian: t, spbe: UJI, tanggal: kemarin, per: 25});
    if (d.total) check((await kaki(p)).endsWith(`dari ${d.total.toLocaleString('id-ID')}`), `${t}: ${await kaki(p)}, not ${d.total}`);
    else check((await p.innerText(AKTIF + ' .kj-tabel')).length > 10, `${t}: an empty list says nothing`);
    check(['waktu', 'periksa', 'tanpa', 'pakai', 'alat'].includes(t) ? d.total > 0 : true, `${t}: the seed has no rows`);
    if (t === 'pakai') check((await p.innerText(AKTIF + ' .kj-tabel')).includes('Petugas Uji (SPV-001)'), 'pakai: the gate staff is not shown');
    for (const f of ['ip', 'tag', 'epc', 'baris_excel', 'skor']) check(!d.baris.some(b => f in b), `${t} sends ${f}`);
    // every sortable column, both ways, no failure
    const n = await p.locator(AKTIF + ' [data-urut]').count();
    for (let i = 0; i < n; i++) for (let j = 0; j < 2; j++) { await p.locator(AKTIF + ' [data-urut]').nth(i).click(); await siap(p); }
    check(await p.locator('.bpt-pantau .kj-galat').isHidden(), `${t}: a sort failed`);
  }

  // ---- sort over the pages, search, filters
  lega();
  await p.goto(WEB + alamat(kemarin, 'periksa')); await siap(p);
  const semua = async () => {
    const x = [];
    for (;;) {
      x.push(...await kolom(p, 'Plat'));
      const lagi = p.locator(AKTIF + ' .fio-kaki [data-geser="1"]');
      if (await lagi.isDisabled()) return x;
      await lagi.click(); await siap(p);
    }
  };
  const HAMPA = 'Tidak terbaca', urutPlat = p.locator(AKTIF + ' [data-urut]').filter({hasText: /^Plat$/});
  await urutPlat.click(); await siap(p);
  const naik = await semua(), ada = naik.filter(x => x !== HAMPA), hampa = naik.filter(x => x === HAMPA);
  sama(naik, [...[...ada].sort(), ...hampa], 'plates ascending over the pages, unread ones last');
  await urutPlat.click(); await siap(p);
  sama(await semua(), [...[...ada].sort().reverse(), ...hampa], 'plates descending');
  check(ada.length > 20 && hampa.length > 0 && naik.length > 25, `plates: ${ada.length} read, ${hampa.length} not`);
  check(!(await kaki(p)).startsWith('1 '), 'the filter must start from another page');
  await p.selectOption(AKTIF + ' [data-saring="arah"]', {index: 1}); await siap(p);
  check((await kaki(p)).startsWith('1 sampai '), 'a filter goes back to page 1: ' + await kaki(p));
  sama([...new Set(await kolom(p, 'Arah'))].length, 1, 'the direction filter');
  await p.fill(AKTIF + ' input.cari', 'tidak ada plat ini'); await siap(p);
  sama(await p.innerText(AKTIF + ' .kj-tabel'), 'Tidak ada yang cocok.', 'a search without a match');
  await p.click(AKTIF + ' .bersih'); await siap(p);
  sama(await p.$$eval(AKTIF + ' :is([data-saring], input.cari)', x => x.map(i => i.value)), ['', '', ''], 'Hapus saringan');
  await p.fill(AKTIF + ' input.cari', 'd4411'); await siap(p);
  check((await kolom(p, 'Plat')).length > 0 && (await kolom(p, 'Plat')).every(x => x === 'D 4411 ABC'), 'a plate typed without its spaces');
  check(await p.evaluate(() => window.kena === undefined), 'stored HTML ran');

  lega();
  // ---- every flag opens its tab, filtered as the server says
  await p.goto(WEB + alamat(kemarin)); await siap(p);
  const bendera = await p.$$eval('.pt-bendera', b => b.map(x => x.dataset.kode));
  sama(bendera, r.tanda.map(t => t.kode), 'the flags');
  check(bendera.length > 0, 'the seed raises no flag');
  for (const [i, t] of r.tanda.entries()) {
    await p.locator('.pt-bendera').nth(i).click(); await siap(p);
    sama((await keadaan(p)).tab, t.bagian, `flag ${t.kode}`);
    for (const [f, v] of Object.entries(t.saring || {})) sama(await p.inputValue(`${AKTIF} [data-saring="${f}"]`), v, `flag ${t.kode} filters ${f}`);
    check(await p.locator(AKTIF + ' .fio-tabel tbody tr').count() > 0, `flag ${t.kode} opens an empty list`);
  }

  lega();
  // ---- a truck's checks by keyboard, its gate event, Esc
  await p.goto(WEB + alamat(kemarin, 'periksa')); await siap(p);
  await p.selectOption(AKTIF + ' [data-saring="hasil"]', 'lolos'); await siap(p);  // a truck with a gate event: after midnight the seed's newest visits have none
  const pertama = p.locator(AKTIF + ' .kj-buka').first(), id = await pertama.getAttribute('data-id');
  await pertama.focus(); await p.keyboard.press('Enter');
  await p.waitForSelector('.modal.show .fio-pasang');
  const rinci = await p.innerText('.modal.show');
  for (const x of ['RFID', 'Kamera plat', 'Face ID', 'Dokumen', 'Palang']) check(rinci.includes(x), `the truck's dialog never says ${x}`);
  // passed green, no record red, not certain amber: in the dialog and in the table
  const warna = sel => p.$$eval(sel + ' .fio-status', x => x.map(e => [e.textContent, e.className.replace('fio-status', '').trim()]));
  const HARUS = {'Lolos': 'positif', 'Tidak tercatat': 'negatif', 'Belum pasti': 'kritis', 'Lewat proses': 'positif', 'Tanpa proses': 'negatif', 'Tag tidak terdaftar': 'negatif', 'Terbaca dari rekaman': 'info', 'Tidak dicek': 'netral', 'Tidak pasti': 'kritis'};
  const terlihat = [...await warna('.modal.show .fio-pasang'), ...await warna(AKTIF + ' .fio-tabel')];
  for (const [t, w] of terlihat) if (HARUS[t]) sama(w, HARUS[t], `the colour of ${t}`);
  check(['Lolos', 'Tidak tercatat', 'Lewat proses'].every(t => terlihat.some(x => x[0] === t)), 'colours not all seen');
  await p.waitForTimeout(500);
  await p.screenshot({path: `${OUT}/pantau-truk.png`});
  // a truck whose process never began: an unregistered tag is no pass, the plate read later says so, with the reason
  const lain = await buka('Administrator', alamat(kemarin, 'periksa')); await siap(lain);
  await lain.selectOption(AKTIF + ' [data-saring="hasil"]', 'rekaman'); await siap(lain);
  const baru = await lain.$$eval(AKTIF + ' .fio-tabel .fio-status', x => x.map(e => [e.textContent, e.className.replace('fio-status', '').trim()]));
  for (const t of ['Tag tidak terdaftar', 'Terbaca dari rekaman', 'Tidak dicek', 'Tidak pasti', 'Belum pasti']) check(baru.some(x => x[0] === t && x[1] === HARUS[t]), `the table never shows ${t} in its colour`);
  await lain.screenshot({path: `${OUT}/pantau-rekaman.png`});
  await lain.locator(AKTIF + ' .kj-buka').first().click(); await lain.waitForSelector('.modal.show .fio-pasang'); await lain.waitForTimeout(500);
  check((await lain.innerText('.modal.show')).includes('Belum pasti: terlalu dekat dengan truk sebelumnya'), 'the dialog never says why it is not certain');
  await lain.screenshot({path: `${OUT}/pantau-rekaman-rinci.png`});
  await tutup(lain, 'a truck without a process');
  await p.click('.modal.show .fio-tombol:has-text("Lihat kejadian gate")');
  await p.waitForSelector('.modal.show h4:has-text("Kejadian di sekitarnya")');
  await p.waitForTimeout(500);
  sama(await p.locator('.modal.show').count(), 1, 'one dialog at a time');
  await p.keyboard.press('Escape');
  await p.waitForSelector('.modal.show', {state: 'detached'}); await p.waitForTimeout(400);
  await p.locator(AKTIF + ' .kj-baris').first().click();
  await p.waitForSelector('.modal.show .fio-pasang'); await p.waitForTimeout(500);
  await p.keyboard.press('Escape');
  await p.waitForSelector('.modal.show', {state: 'detached'}); await p.waitForTimeout(400);
  sama(await p.evaluate(() => document.activeElement.dataset.id), id, 'the focus after Esc');
  // a passing with photos from Tanpa proses
  await keTab(p, 'tanpa');
  await p.locator(AKTIF + ' .kj-buka').first().click();
  await p.waitForSelector('.modal.show h4:has-text("Kejadian di sekitarnya")'); await p.waitForTimeout(500);
  await p.keyboard.press('Escape'); await p.waitForSelector('.modal.show', {state: 'detached'}); await p.waitForTimeout(400);

  lega();
  // ---- the URL: a refresh, an empty day, malformed values
  await p.reload(); await siap(p);
  sama((await keadaan(p)).url, [UJI, kemarin, 'tanpa'], 'a refresh');
  await p.goto(WEB + alamat('2024-01-05', 'periksa')); await siap(p);
  check(await p.locator('.pt-belum').count() > 0 && !(await p.innerText('.pt-kartu')).includes('NaN'), 'a day before any record shows zeros');
  for (const t of TAB) { await keTab(p, t); check((await p.innerText(AKTIF)).trim().length > 5, `an empty day: ${t} is blank`); }
  await p.screenshot({path: `${OUT}/pantau-kosong.png`});
  await p.goto(WEB + alamat('2026-13-45', 'constructor', 'BUKAN-ADA')); await siap(p);
  k = await keadaan(p);
  check(k.tab === 'waktu' && k.tanggal === hariIni && k.spbe && k.spbe !== 'BUKAN-ADA', `malformed values in the URL: ${JSON.stringify(k)}`);
  await p.goto(WEB + alamat(tambah(hariIni, 3))); await siap(p);
  sama((await keadaan(p)).tanggal, hariIni, 'a day in the future');

  lega();
  // ---- a failed read: one line and Coba lagi
  p.boleh = /bpt\.pantau\./;
  await p.route(/bpt\.pantau\./, x => x.fulfill({status: 500, json: {}}));
  await p.click('.bpt-pantau [data-tab="alat"]');
  await p.waitForSelector('.bpt-pantau .kj-galat:not([hidden])'); await p.waitForTimeout(500);
  check((await p.innerText('.bpt-pantau .kj-galat')).includes('Data belum bisa dimuat.'), 'the failure line');
  sama([await p.locator(AKTIF + ' .bpt-memuat:visible').count(), await p.locator('.modal.show').count()], [0, 0], 'Memuat or a dialog over a failed read');
  await p.unroute(/bpt\.pantau\./);
  await p.click('.bpt-pantau .kj-galat button'); await siap(p);
  check(await p.locator('.bpt-pantau .kj-galat').isHidden() && await p.locator(AKTIF + ' .fio-tabel').count() === 1, 'Coba lagi');
  p.boleh = null; p.errs = p.errs.filter(e => !/(500|Internal)/i.test(e));

  // ---- live: an event stored meanwhile, on today only
  await keTab(p, 'periksa');
  await p.selectOption('.bpt-pantau .pt-spbe', UJI); await siap(p);
  await p.evaluate(() => (window.__tanda = 1));
  await p.waitForTimeout(2500);  // the doc room is joined
  const {plat} = isiUji(1);
  check(await p.waitForFunction(([a, x]) => document.querySelector(a + ' .kj-tabel').textContent.includes(x), [AKTIF, plat], {timeout: 5000}).then(() => true, () => false), `the new event ${plat} did not show within 5 s (socketio running?)`);
  check(await p.evaluate(() => window.__tanda === 1), 'the page reloaded');

  // ---- the download menu offers this report
  const unduh = p.locator('.bpt-pantau .pt-unduh button').first();
  check(await unduh.isVisible(), 'no Unduh button');
  // leaving and coming back keeps one page and the view
  await p.evaluate(() => frappe.set_route('kejadian-gate')); await p.waitForSelector('.bpt-kejadian:not(.bpt-pantau)', {state: 'visible'});
  await p.evaluate(() => frappe.set_route('pantau-spbe')); await p.waitForSelector('.bpt-pantau', {state: 'visible'}); await siap(p);
  sama([await p.locator('.bpt-pantau').count(), (await keadaan(p)).spbe, (await keadaan(p)).tab], [1, UJI, 'periksa'], 'coming back');
  await tutup(p, 'Administrator');

  // ---- everyone else: refused by the server too
  for (const user of ['mor3@contoh.test', 'operator@chunur.test']) {
    p = await buka(user, '/desk');
    p.boleh = /bpt\.pantau\.|pantau/;
    check(!await p.evaluate(() => Object.values(frappe.boot.workspace_sidebar_item).some(s => s.items?.some(i => i.link_to === 'pantau-spbe'))), `${user} has the menu item`);
    for (const m of ['ringkasan', 'daftar?bagian=waktu']) {
      const s = await p.evaluate(m => fetch('/api/method/bpt.pantau.' + m).then(r => r.status), m);
      sama(s, 403, `${user}: ${m}`);
    }
    await p.context().close();
  }

  // ---- both themes and three widths, every tab
  for (const tema of ['light', 'dark']) for (const lebar of [1440, 820, 390]) {
    lega();
    p = await buka('Administrator', alamat(kemarin), {tema, lebar});
    await siap(p);
    await p.evaluate(t => document.documentElement.setAttribute('data-theme', t), tema);
    for (const t of TAB) {
      await keTab(p, t);
      const siapa = `${tema} ${lebar} ${t}`;
      check(await p.evaluate(() => document.scrollingElement.scrollWidth <= innerWidth), `${siapa}: the page scrolls sideways`);
      sama(await inset(p), [], `${siapa}: insets`);
      if (lebar === 1440) check(await p.$$eval(AKTIF + ' .kj-tabel table', x => x.every(t => t.scrollWidth <= t.closest('.kj-daftar').clientWidth)), `${siapa}: the table is wider than its card`);
      await p.screenshot({path: `${OUT}/pantau-${t}-${tema}-${lebar}.png`, fullPage: true});
    }
    await tutup(p, `${tema} ${lebar}`);
  }
} catch (e) {
  check(false, 'stopped: ' + e.stack.slice(0, 700));
} finally {
  await browser.close();
  py(`frappe.db.delete("Sessions", {"sid": ("in", ${JSON.stringify(sids.length ? sids : ['-'])})}); frappe.db.commit()`);
}
console.log(fails.length ? `pantau_desk: ${fails.length} gagal` : 'pantau_desk: lulus');
process.exit(fails.length ? 1 : 0);
