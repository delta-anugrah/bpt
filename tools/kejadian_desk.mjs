// Kejadian Gate in real Desk (bpt.localhost:8001; env CRAWL_SITE another tunggal site, BPT_PORT another port, BPT_BENCH the bench).
// Needs `bench start` (web and socketio) and seed_demo's users. The events come from `bpt.kejadian.isi_uji` on SPBE-UJI3 and on
// the SPBE of PT Chunur (test SPBEs only: it deletes that SPBE's events first), run by this script; the rows stay.
//   mor3: opens on Laporan with Hari ini pressed; the ranges; the cards are laporan's figures and every bar adds up; the
//     incomplete-data and silent-PC lines; an empty range; a day's bar opens its hours; a bad date in the URL; refresh and
//     Back keep the view; a row by mouse and by keyboard opens both photos and the events around, Esc closes and gives the
//     focus back; sort (empty values last), page and filter over all rows; stored HTML and values of an odd type are text;
//     a new event shows within 5 s and leaves the rows-per-page dropdown alone; an older answer never covers a newer one; a
//     pressed range moves on past midnight; a failed read or draw is one line with Coba lagi; five visits leave one of each chart.
//   operator CNR (SPBE User): no photo asked for, no SPBE choice. Pemilik MBD (BPT only): no menu item, back to Desk home.
//   Both themes at 1440 and 390 px: no sideways scroll, equal insets, no browser calendar; stills to out/kejadian-*.png
//     (env KEJADIAN_OUT another folder).
// Fails on any dialog, JS or console error, or HTTP 4xx/5xx. Last line `kejadian_desk: lulus`.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = process.env.KEJADIAN_OUT || new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'bpt.localhost', WEB = `http://${SITE}:${process.env.BPT_PORT || 8001}`, UJI = 'SPBE-UJI3';
const py = code => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(SITE)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = user => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
const isiUji = (kode, baru = 0) => JSON.parse(py(`import json
from bpt import kejadian
frappe.set_user("Administrator"); print(json.dumps(kejadian.isi_uji(${JSON.stringify(kode)}, baru=${baru})))`));
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true});
const fails = [], sids = [];
const check = (ok, what) => { if (!ok) { fails.push(what); console.log('GAGAL ' + what); } };
const sama = (a, b, what) => check(JSON.stringify(a) === JSON.stringify(b), `${what}: ${JSON.stringify(a)}, not ${JSON.stringify(b)}`);

async function buka(user, path, {lebar = 1440, tema = 'light', sentuh = false} = {}) {
  const sid = login(user);
  sids.push(sid);
  const ctx = await browser.newContext({viewport: {width: lebar, height: 900}, ...(sentuh ? {hasTouch: true, isMobile: true} : {})});
  await ctx.addCookies([{name: 'sid', value: sid, url: WEB}]);
  const p = await ctx.newPage();
  p.setDefaultTimeout(20000); p.setDefaultNavigationTimeout(Number(process.env.DESK_NAV_MS) || 60000);
  p.errs = []; p.foto = []; p.boleh = null;  // `boleh`: a failure this test makes on purpose
  p.on('pageerror', e => p.errs.push('js: ' + e.message));
  p.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource/.test(m.text()) && p.errs.push('console: ' + m.text()));
  p.on('response', r => r.status() >= 400 && !/socket\.io/.test(r.url()) && !p.boleh?.test(r.url()) && p.errs.push(`http ${r.status()} ${r.url()}`));
  p.on('request', r => /\/files\//.test(r.url()) && p.foto.push(r.url()));
  await p.addInitScript(t => { try { localStorage.setItem('bpt_panduan', 'x'); } catch (e) {} window.__tema = t; }, tema);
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
const siap = p => p.waitForFunction(() => {
  const r = document.querySelector('.bpt-kejadian');
  return r && !r.querySelector('.kj-lembar:not([hidden]) .bpt-memuat') && r.querySelector('.kj-lembar:not([hidden]) :is(.fio-ubin, .fio-tabel, .fio-kosong)') && !frappe.request.ajax_count;
}, null, {timeout: 60000}).then(() => p.waitForTimeout(150));
const minta = (p, method, args) => p.evaluate(([m, a]) => frappe.xcall('bpt.kejadian.' + m, a, 'GET'), [method, args]);
const keadaan = p => p.evaluate(() => {
  const q = new URLSearchParams(location.search), tgl = k => frappe.datetime.user_to_str(document.querySelector(`.bpt-kejadian .kj-${k} input`).value);
  return {tab: document.querySelector('.bpt-kejadian .fio-tab .aktif')?.dataset.tab, dari: tgl('dari'), sampai: tgl('sampai'),
    tekan: [...document.querySelectorAll('.bpt-kejadian [data-hari][aria-pressed=true]')].map(b => b.dataset.hari),
    url: Object.fromEntries(['tab', 'spbe', 'dari', 'sampai'].map(k => [k, q.get(k)])), hariIni: frappe.datetime.system_datetime().slice(0, 10)};
});
const kartu = p => p.$$eval('.bpt-kejadian .kj-kartu .fio-ubin', u => Object.fromEntries(u.map(x => [x.dataset.kartu, +x.querySelector('.fio-ubin-angka span').textContent.replace(/\D/g, '')])));
const kosong = p => p.$eval('.bpt-kejadian', r => [r.querySelectorAll('.kj-grafik').length, r.querySelector('.kj-hampa')?.textContent || '']);
const tambah = (hari, n) => new Date(Date.parse(hari + 'T00:00:00Z') + n * 864e5).toISOString().slice(0, 10);
const tabel = p => p.locator('.bpt-kejadian .kj-lembar:not([hidden]) .kj-tabel');
const kolom = async (p, judul) => p.evaluate(j => {
  const t = document.querySelector('.bpt-kejadian .kj-lembar:not([hidden]) .kj-tabel table'), i = [...t.querySelectorAll('th')].findIndex(h => h.textContent.trim() === j);
  return [...t.tBodies[0].rows].map(r => r.cells[i].textContent.trim());
}, judul);
// a control's text starts as far from its left edge as its icon ends from the right one
const inset = p => p.evaluate(() => {
  const salah = [];
  for (const i of document.querySelectorAll('.bpt-kejadian .kj-saring input')) {
    if (i.type === 'date') salah.push('a browser calendar');
    const c = getComputedStyle(i), kanan = parseFloat(c.backgroundPositionX.match(/calc\(100% - ([\d.]+)px\)/)?.[1] ?? 'NaN');
    if (Math.abs(parseFloat(c.paddingLeft) - kanan) > 1) salah.push(`date ${c.paddingLeft} / ${c.backgroundPositionX}`);
  }
  for (const s of document.querySelectorAll('.bpt-kejadian .kj-lembar:not([hidden]) select, .bpt-kejadian .kj-saring select')) {
    if (!s.offsetParent) continue;
    const c = getComputedStyle(s), kanan = parseFloat(c.backgroundPositionX.match(/calc\(100% - ([\d.]+)px\)/)?.[1] ?? 'NaN') + 4;  // the chevron's own air
    if (Math.abs(parseFloat(c.paddingLeft) - kanan) > 1) salah.push(`select ${c.paddingLeft} / ${c.backgroundPositionX}`);
  }
  return salah;
});

try {
  const uji = isiUji(UJI);
  const kemarin = uji.kemarin, hariIni = tambah(kemarin, 1);

  // ---- mor3: the report
  let p = await buka('mor3@contoh.test', '/desk/kejadian-gate');
  await siap(p);
  let k = await keadaan(p);
  sama([k.tab, k.tekan, k.dari, k.sampai], ['laporan', ['1'], k.hariIni, k.hariIni], 'it opens on the report of today');
  check(k.url.tab === 'laporan' && k.url.dari === k.hariIni && k.url.spbe, `the URL follows: ${JSON.stringify(k.url)}`);
  await p.selectOption('.bpt-kejadian .kj-spbe', UJI);
  await siap(p);
  sama((await kosong(p)), [0, 'Belum ada kendaraan lewat di rentang ini.'], 'a range without rows');
  sama(await p.locator('.kj-mulai').count(), 0, 'the start line of a gate recording long before');
  check(!await p.locator('.kj-putus').count(), 'the incomplete-data line without an outage');
  for (const [hari, n] of [['7', 7], ['30', 30]]) {
    await p.click(`.bpt-kejadian [data-hari="${hari}"]`);
    await siap(p);
    k = await keadaan(p);
    sama([k.tekan, k.dari, k.sampai], [[hari], tambah(hariIni, 1 - n), hariIni], `the ${n}-day range`);
    sama(await p.locator('.kj-deret .kj-kol').count(), n, `a bar a day over ${n} days`);
    // the seed starts 40 days back: inside the 30 days before the 30-day range, so no comparison is shown there
    const mulai = await p.locator('.kj-mulai').innerText({timeout: 500}).catch(() => ''), banding = (await p.innerText('.kj-kartu')).includes('hari sebelumnya');
    check(n === 7 ? !mulai && banding : /^Catatan yang tersimpan mulai \d+ \S+ 20\d\d\.$/.test(mulai) && !banding, `since when it records, over ${n} days: "${mulai}", compared: ${banding}`);
  }
  // a date typed by hand presses none; then yesterday alone
  await p.fill('.bpt-kejadian .kj-sampai input', kemarin.split('-').reverse().join('-'));
  await p.press('.bpt-kejadian .kj-sampai input', 'Tab');
  await siap(p);
  k = await keadaan(p);
  sama([k.tekan, k.sampai, k.url.sampai], [[], kemarin, kemarin], 'a date typed by hand');
  // a day's bar opens its hours, Back goes back
  const tombol = p.locator('.kj-deret button.kj-kol').last();
  check((await tombol.getAttribute('aria-label')).includes('Tanpa proses'), 'a bar says its figures');
  await tombol.click();
  await siap(p);
  k = await keadaan(p);
  sama([k.dari, k.sampai, await p.locator('.kj-deret .kj-kol').count()], [kemarin, kemarin, 24], "a day's bar opens its hours");
  await p.goBack();
  await siap(p);
  sama((await keadaan(p)).dari, tambah(hariIni, -29), 'Back after a bar');
  await p.goForward();
  await siap(p);

  const d = await minta(p, 'laporan', {spbe: UJI, dari: kemarin, sampai: kemarin});
  sama(await kartu(p), {total: d.kartu.total, proses: d.kartu.proses, tanpa: d.kartu.tanpa, belum: d.kartu.belum}, 'the cards');
  check(d.kartu.total === 36 && d.kartu.tanpa > 0 && d.kartu.belum > 0, `the seed: ${JSON.stringify(d.kartu)}`);
  const batang = await p.$$eval('.kj-deret .kj-kol', b => b.map(x => [+x.dataset.total, [...x.querySelectorAll('.kj-seg')].reduce((n, s) => n + +s.dataset.n, 0)]));
  check(batang.every(([a, b]) => a === b), `a bar does not add up: ${JSON.stringify(batang)}`);
  sama(batang.map(b => b[0]), d.deret.map(r => r.proses + r.tanpa + r.belum), 'the bars');
  const teks = await p.innerText('.bpt-kejadian .kj-angka');
  for (const x of ['Lewat proses', 'Tanpa proses', 'Belum pasti', 'Tombol di tablet', 'Palang Darurat', 'Bukan dari aplikasi', 'Tidak pasti', 'truk terdaftar', 'hari sebelumnya']) check(teks.includes(x), `the report never says ${x}`);
  check(!/remote/i.test(teks), 'the report says remote');
  const putus = await p.innerText('.kj-putus').catch(() => '');
  check(/^Data tidak lengkap: 2 jam 10 menit alat putus \(.*2 jam, .*10 menit\)\. Truk yang lewat saat itu bisa tidak tercatat\.$/.test(putus), `the incomplete-data line: ${putus}`);
  sama(await p.locator('.kj-deret .kj-buta').count(), 3, 'hours hatched');
  // the hover and the keyboard
  await p.locator('.kj-deret .kj-kol').nth(6).hover();
  check((await p.innerText('.kj-tip')).includes('Tanpa proses'), 'no tooltip');
  await p.locator('.kj-deret .kj-kol').first().focus();
  await p.keyboard.press('ArrowRight');
  sama(await p.evaluate(() => document.activeElement.dataset.fokus), 'deret-1', 'the arrow keys on a chart');
  await p.click('.kj-deret summary');
  sama(await p.locator('.kj-deret details tbody tr').count(), 24, 'the figures as a table');
  // a refresh opens the same view; a bad date in the URL is today
  await p.reload(); await siap(p);
  k = await keadaan(p);
  sama([k.dari, k.sampai, k.url.spbe], [kemarin, kemarin, UJI], 'a refresh');
  await p.goto(`${WEB}/desk/kejadian-gate?tab=x&spbe=${UJI}&dari=2026-13-45&sampai=kemarin`); await siap(p);
  k = await keadaan(p);
  sama([k.tab, k.dari, k.tekan], ['laporan', hariIni, ['1']], 'malformed values in the URL');
  await p.goto(`${WEB}/desk/kejadian-gate?tab=constructor&spbe=${UJI}&dari=${kemarin}&sampai=${kemarin}`); await siap(p);
  sama((await keadaan(p)).tab, 'laporan', 'a tab named after an object\'s own method');
  await p.goto(`${WEB}/desk/kejadian-gate?spbe=BUKAN-ADA&dari=${kemarin}&sampai=${kemarin}`); await siap(p);
  check((await keadaan(p)).url.spbe !== 'BUKAN-ADA' && await p.locator('.bpt-kejadian .kj-spbe').inputValue(), 'an unknown SPBE in the URL');

  // the PC's line, with the answer's `pc` changed on the way in
  for (const [pc, harap] of [[{lapor: `${kemarin} 08:15:00`, basi: true}, 'PC gate belum mengirim data sejak'], [{lapor: null, basi: true}, 'PC gate belum pernah mengirim data.'], [{lapor: `${kemarin} 08:15:00`, basi: false}, null], [null, null]]) {
    await p.route(/bpt\.kejadian\.laporan/, async r => { const j = await r.fetch(), b = await j.json(); b.message.pc = pc; await r.fulfill({response: j, json: b}); });
    await p.goto(`${WEB}/desk/kejadian-gate?spbe=${UJI}&dari=${kemarin}&sampai=${kemarin}`); await siap(p);
    const x = await p.locator('.kj-pc').innerText({timeout: 500}).catch(() => null);
    check(harap ? x?.startsWith(harap) && (!pc.lapor || x.endsWith('Kejadian sesudah itu belum masuk.')) : x === null, `the PC line for ${JSON.stringify(pc)}: ${x}`);
    await p.unroute(/bpt\.kejadian\.laporan/);
  }
  // a gate that never sent an event: no zeros that read as fact
  await p.route(/bpt\.kejadian\.laporan/, async r => { const j = await r.fetch(), b = await j.json(); Object.assign(b.message, {sejak: null, utuh: false}); b.message.kartu.total = 0; await r.fulfill({response: j, json: b}); });
  await p.goto(`${WEB}/desk/kejadian-gate?spbe=${UJI}&dari=${kemarin}&sampai=${kemarin}`); await siap(p);
  sama([await kosong(p), await p.locator('.kj-kartu').count()], [[0, 'Gate ini belum mengirim kejadian.'], 0], 'a gate that never recorded');
  await p.unroute(/bpt\.kejadian\.laporan/);
  // a failed read: one line, no dialog, and Coba lagi
  p.boleh = /bpt\.kejadian\./;
  await p.route(/bpt\.kejadian\./, r => r.fulfill({status: 500, json: {}}));
  await p.click('.bpt-kejadian [data-hari="7"]');
  await p.waitForSelector('.kj-galat:not([hidden])');
  check((await p.innerText('.kj-galat')).includes('Data belum bisa dimuat.'), 'the failure line');
  await p.waitForTimeout(500);
  sama(await p.locator('.kj-lembar:not([hidden]) .bpt-memuat:visible').count(), 0, 'Memuat stays under the failure line');
  await p.unroute(/bpt\.kejadian\./);
  await p.click('.kj-galat button'); await siap(p);
  check(await p.locator('.kj-galat').isHidden() && await p.locator('.kj-deret').count() === 1, 'Coba lagi');
  // over the lists' call limit: the server's refusal is the same line, no dialog
  await p.click('.bpt-kejadian [data-tab="lewat"]'); await siap(p);
  await p.route(/bpt\.kejadian\.lewat/, r => r.fulfill({status: 417, json: {exc_type: 'ValidationError', _server_messages: JSON.stringify([JSON.stringify({message: 'Terlalu sering memuat daftar kejadian. Coba lagi sebentar lagi.', raise_exception: 1})])}}));
  await p.click('.bpt-kejadian [data-hari="30"]');
  await p.waitForSelector('.kj-galat:not([hidden])');
  await p.waitForTimeout(500);
  sama(await p.locator('.modal.show').count(), 0, 'a dialog over the call limit');
  await p.unroute(/bpt\.kejadian\.lewat/);
  await p.click('.kj-galat button'); await siap(p);
  await p.click('.bpt-kejadian [data-hari="7"]'); await siap(p);
  // an answer the list cannot draw says so too
  await p.route(/bpt\.kejadian\.lewat/, async r => { const j = await r.fetch(), b = await j.json(); b.message.baris = [null]; await r.fulfill({response: j, json: b}); });
  await p.click('.bpt-kejadian [data-hari="30"]');
  check(await p.waitForSelector('.kj-galat:not([hidden])', {timeout: 8000}).then(() => true, () => false), 'a list that cannot be drawn says nothing');
  await p.unroute(/bpt\.kejadian\.lewat/);
  if (await p.locator('.kj-galat').isVisible()) await p.click('.kj-galat button');
  else await p.click('.bpt-kejadian [data-hari="7"]');
  await siap(p);
  check(await tabel(p).locator('.kj-baris').count() > 0, 'Coba lagi after a list that could not be drawn');
  p.boleh = null; p.errs = p.errs.filter(e => !/(500|Internal|null)/i.test(e));

  // a row: by mouse on the report's list, by keyboard on the list tab
  await p.goto(`${WEB}/desk/kejadian-gate?tab=lewat&spbe=${UJI}&dari=${kemarin}&sampai=${kemarin}`); await siap(p);
  await p.locator('.kj-lembar:not([hidden]) [data-urut="1"]').click(); await siap(p);  // oldest first
  const id = await tabel(p).locator('.kj-buka').first().getAttribute('data-id');
  sama(id, uji.foto, 'the seed\'s passing with photos is the first');
  await p.waitForFunction(() => document.querySelector('.kj-lembar:not([hidden]) .kj-mini')?.naturalWidth > 0).catch(() => check(false, 'the thumbnail never loaded'));
  await tabel(p).locator('.kj-buka').first().focus();
  await p.keyboard.press('Enter');
  await p.waitForSelector('.modal.show .kj-sekitar li');
  await p.waitForFunction(() => [...document.querySelectorAll('.modal.show .kj-foto img')].filter(i => i.naturalWidth > 0).length === 2).catch(() => check(false, 'the dialog lacks its two photos'));
  const rinci = await p.innerText('.modal.show');
  for (const x of ['Tag RFID terbaca', 'Palang digerakkan', 'Kendaraan ditahan', 'Tombol di tablet', '9F3A', 'KODE_ANEH', 'JALUR-X', '{"toString":1,"valueOf":1}', '{"x":1}, ["IN"], constructor, 5', '<img src=x onerror=window.kena=1>']) check(rinci.includes(x), `the detail never says ${x}`);
  check(!rinci.includes('E280'), 'the detail shows a full tag');
  await p.waitForTimeout(500);  // it slides in, then takes the focus
  check(await p.evaluate(() => document.querySelector('.modal.show').contains(document.activeElement)), 'the focus is outside the dialog');
  if (process.env.KEJADIAN_OUT) await p.screenshot({path: `${OUT}/kejadian-detail.png`});
  await p.keyboard.press('Escape');
  await p.waitForSelector('.modal.show', {state: 'detached'});
  await p.waitForTimeout(400);
  sama(await p.evaluate(() => document.activeElement.dataset.id), id, 'the focus after Esc');
  // one neighbour that cannot be described shows its data; the photos and the rest stay
  await p.route(/bpt\.kejadian\.rinci/, async r => { const j = await r.fetch(), b = await j.json(); delete b.message.label.action; await r.fulfill({response: j, json: b}); });
  await tabel(p).locator('.kj-buka').first().click();
  await p.waitForSelector('.modal.show .kj-sekitar li');
  sama([await p.locator('.modal.show .kj-foto img').count(), (await p.innerText('.modal.show')).includes('"action":"open"'), (await p.innerText('.modal.show')).includes('JALUR-X')], [2, true, true], 'a neighbour that cannot be described');
  await p.unroute(/bpt\.kejadian\.rinci/);
  await p.waitForTimeout(500);
  await p.keyboard.press('Escape'); await p.waitForSelector('.modal.show', {state: 'detached'}); await p.waitForTimeout(400);
  // where the plate comes from, and the camera's own read; the model's name only when the server tells it (`pembaca`)
  const sumber = [
    [{plate: 'D 1 UJI', tag_plate: 'D 1 UJI', data: {plate_by: 'camera', camera_plate: 'D 1 UJI'}}, 'D 1 UJI dari RFID dari kamera', null, 'D 1 UJI'],
    [{plate: null, tag_plate: 'D 1 UJI', data: {camera_plate: null}}, 'D 1 UJI dari RFID', null, 'Tidak terbaca'],
    [{plate: 'D 2 UJI', tag_plate: 'D 1 UJI', data: {plate_by: 'camera'}}, 'D 2 UJI dari kamera', 'D 1 UJI', 'D 2 UJI'],
    [{plate: 'D 2 UJI', tag_plate: null, pembaca: 'Claude', data: {plate_by: 'camera'}}, 'D 2 UJI dari kamera', null, 'D 2 UJI Claude'],
    [{plate: null, tag_plate: null, photo_note: 'NO_PLATE', data: {}}, 'Tidak terbaca', null, 'Tidak terbaca'],
  ];
  for (const [i, [ubah, ...harap]] of sumber.entries()) {
    await p.route(/bpt\.kejadian\.rinci/, async r => { const j = await r.fetch(), b = await j.json(); Object.assign(b.message.kejadian, ubah); await r.fulfill({response: j, json: b}); });
    await tabel(p).locator('.kj-buka').first().click();
    await p.waitForSelector('.modal.show .fio-pasang');
    const isi = await p.$$eval('.modal.show .fio-pasang-label', l => Object.fromEntries(l.map(x => [x.textContent.replace(/:$/, ''), x.nextElementSibling.textContent.replace(/\s+/g, ' ').trim()])));
    sama(['Plat', 'Plat dari tag RFID', 'Kamera plat'].map(k => isi[k] ?? null), harap, `the plate's source ${i}`);
    if (process.env.KEJADIAN_OUT) await p.screenshot({path: `${OUT}/kejadian-plat-${i}.png`});
    await p.unroute(/bpt\.kejadian\.rinci/);
    await p.waitForTimeout(500);
    await p.keyboard.press('Escape'); await p.waitForSelector('.modal.show', {state: 'detached'}); await p.waitForTimeout(400);
  }
  await tabel(p).locator('.kj-buka').first().click(); await p.waitForSelector('.modal.show .kj-sekitar li');
  await p.waitForTimeout(500);
  await p.keyboard.press('Escape'); await p.waitForSelector('.modal.show', {state: 'detached'}); await p.waitForTimeout(400);

  // sort by plate over all the rows, both ways; a filter on page 2 starts at page 1; Hapus saringan
  await p.click('.bpt-kejadian [data-hari="30"]'); await siap(p);
  const semuaPlat = async () => {
    const x = [];
    for (;;) {
      x.push(...await kolom(p, 'Plat'));
      const lagi = tabel(p).locator('[data-geser="1"]');
      if (await lagi.isDisabled()) return x;
      await lagi.click(); await siap(p);
    }
  };
  await tabel(p).locator('[data-urut="2"]').click(); await siap(p);
  const naik = await semuaPlat();
  await tabel(p).locator('[data-urut="2"]').click(); await siap(p);
  const turun = await semuaPlat();
  const HAMPA = 'Tidak terbaca', terbaca = naik.filter(x => x !== HAMPA).sort(), hampa = naik.filter(x => x === HAMPA);
  sama(naik, [...terbaca, ...hampa], 'plates ascending over the pages, unread ones last');
  sama(turun, [...terbaca].reverse().concat(hampa), 'plates descending over the pages, unread ones last');
  check(terbaca.length > 50 && hampa.length > 5, `plates: ${terbaca.length} read, ${hampa.length} unread`);
  const kaki = () => tabel(p).locator('.fio-kaki span').innerText();
  check(!(await kaki()).startsWith('1 '), 'the filter must start from another page');
  // Arah and Cara palang dibuka sort too, and an unknown direction stays last
  for (const j of ['Arah', 'Cara palang dibuka']) {
    const b = tabel(p).locator('[data-urut]', {hasText: j});
    if (!await b.count()) { check(false, `${j} does not sort`); continue; }
    await b.click(); await siap(p); const a = (await kolom(p, j))[0];
    await b.click(); await siap(p); const z = (await kolom(p, j))[0];
    check(a !== z && ![a, z].includes('Arah tidak diketahui'), `${j} sorted: ${a} / ${z}`);
  }
  await tabel(p).locator('[data-urut="1"]').click(); await siap(p);
  await tabel(p).locator('[data-geser="1"]').click(); await siap(p);
  await p.locator('.kj-lembar:not([hidden]) [data-saring="process"]').selectOption('NO');
  await p.waitForTimeout(500); await siap(p);
  check((await kaki()).startsWith('1 sampai 25 '), 'a filter goes back to page 1: ' + await kaki());
  check((await kolom(p, 'Proses')).every(x => x === 'Tanpa proses'), 'the process filter');
  await p.locator('.kj-lembar:not([hidden]) input.cari').fill('tidak ada plat ini');
  await p.waitForTimeout(500); await siap(p);
  sama(await tabel(p).innerText(), 'Tidak ada yang cocok.', 'a search without a match');
  await p.locator('.kj-lembar:not([hidden]) input.cari').fill('d4411');
  await p.waitForTimeout(500); await siap(p);
  check((await kolom(p, 'Plat')).every(x => x === 'D 4411 ABC'), 'a plate typed without its spaces');
  await p.locator('.kj-lembar:not([hidden]) .bersih').click();
  await p.waitForTimeout(500); await siap(p);
  sama(await p.$$eval('.kj-lembar:not([hidden]) :is([data-saring], input.cari)', x => x.map(i => i.value)), ['', '', ''], 'Hapus saringan');

  // every event of the day; stored HTML is text
  await p.goto(`${WEB}/desk/kejadian-gate?tab=semua&spbe=${UJI}&dari=${kemarin}&sampai=${kemarin}`); await siap(p);
  await tabel(p).locator('[data-per]').selectOption('100'); await siap(p);
  const isi = await tabel(p).innerText();
  for (const x of ['KODE_ANEH', 'JALUR-X', '{"toString":1,"valueOf":1}', '{"x":1}, ["IN"], constructor, 5', '{"lanes":"IN-1"}', 'KODE_BARU', '{"catatan":"<img src=x onerror=window.kena=1>"}', 'PT <img src=x onerror=window.kena=1> & Rekan', 'Alat palang dan loop RELAY-1', 'Tag RFID terbaca']) check(isi.includes(x), `Semua kejadian never says ${x}`);
  check(await p.evaluate(() => window.kena === undefined), 'stored HTML ran');
  if (process.env.KEJADIAN_OUT) await p.screenshot({path: `${OUT}/kejadian-semua.png`});

  // live: an event stored meanwhile
  await p.click('.bpt-kejadian [data-tab="lewat"]'); await siap(p);
  sama(await p.$$eval('.bpt-kejadian .kj-lembar:not([hidden])', x => x.map(l => l.dataset.lembar)), ['lewat'], 'one tab at a time, going back too');
  await p.click('.bpt-kejadian [data-hari="1"]'); await siap(p);
  await p.evaluate(() => (window.__tanda = 1));
  await p.waitForTimeout(2500);  // the doc room is joined
  isiUji(UJI, 1);
  await p.waitForSelector('.kj-lembar:not([hidden]) [data-per]');
  await p.evaluate(() => (document.querySelector('.kj-lembar:not([hidden]) [data-per]').__sama = 1));
  const {plat} = isiUji(UJI, 1);
  check(await p.waitForFunction(x => document.querySelector('.kj-lembar:not([hidden]) .kj-tabel').textContent.includes(x), plat, {timeout: 5000}).then(() => true, () => false), `the new event ${plat} did not show within 5 s (socketio running?)`);
  check(await p.evaluate(() => document.querySelector('.kj-lembar:not([hidden]) [data-per]').__sama === 1), 'a live redraw replaced the rows-per-page dropdown');
  check(/dari 2$/.test(await tabel(p).locator('.fio-kaki span').innerText()), 'the foot did not count the new event');
  await p.click('.bpt-kejadian [data-tab="laporan"]'); await siap(p);
  sama((await kartu(p)).total, 2, 'the report after the new event');
  isiUji(UJI, 1);
  check(await p.waitForFunction(() => document.querySelector('.kj-kartu .fio-ubin-angka span')?.textContent === '3', null, {timeout: 5000}).then(() => true, () => false), 'the report did not follow within 5 s');
  check(await p.evaluate(() => window.__tanda === 1), 'the page reloaded');
  // two quiet refreshes, the first answer the last to come: it is dropped
  let ke = 0, dijawab = 0;
  await p.route(/bpt\.kejadian\.laporan/, async r => {
    const n = ++ke, j = await r.fetch(), b = await j.json();
    b.message.kartu.total = n === 1 ? 111 : 222;
    if (n === 1) await new Promise(ok => setTimeout(ok, 2500));
    await r.fulfill({response: j, json: b});
    dijawab++;
  });
  const kabar = () => p.evaluate(s => frappe.realtime.socket.listeners('bpt_spbe').forEach(f => f({spbe: s})), UJI);
  await kabar(); await p.waitForTimeout(900); await kabar();
  for (let i = 0; i < 120 && dijawab < 2; i++) await p.waitForTimeout(250);  // both answered, however slow the machine
  await p.waitForTimeout(500);
  sama([ke, (await kartu(p)).total], [2, 222], 'an older quiet answer over a newer one');
  await p.unroute(/bpt\.kejadian\.laporan/);
  // past midnight a pressed range moves on, on a tab switch and on coming back
  const besok = n => p.evaluate(h => { const asli = frappe.datetime.__asli ||= frappe.datetime.system_datetime; frappe.datetime.system_datetime = (...a) => h + asli.apply(frappe.datetime, a).slice(10); }, tambah(hariIni, n));
  await besok(1);
  await p.click('.bpt-kejadian [data-tab="lewat"]'); await siap(p);
  k = await keadaan(p);
  sama([k.tekan, k.dari, k.sampai], [['1'], tambah(hariIni, 1), tambah(hariIni, 1)], 'a tab switch after midnight');
  await p.evaluate(() => frappe.set_route('data-kendaraan')); await p.waitForSelector('.bpt-kendaraan', {state: 'visible'});
  await besok(2);
  await p.evaluate(() => frappe.set_route('kejadian-gate')); await p.waitForSelector('.bpt-kejadian', {state: 'visible'}); await p.waitForTimeout(900); await siap(p);
  k = await keadaan(p);
  sama([k.tekan, k.dari, k.sampai], [['1'], tambah(hariIni, 2), tambah(hariIni, 2)], 'coming back after midnight');
  await p.evaluate(() => (frappe.datetime.system_datetime = frappe.datetime.__asli));
  await p.click('.bpt-kejadian [data-hari="7"]'); await siap(p);
  await p.click('.bpt-kejadian [data-tab="laporan"]'); await siap(p);

  // five visits: one page, one chart per card
  for (let i = 0; i < 5; i++) {
    await p.evaluate(() => frappe.set_route('data-kendaraan')); await p.waitForSelector('.bpt-kendaraan', {state: 'visible'});
    await p.evaluate(() => frappe.set_route('kejadian-gate')); await p.waitForSelector('.bpt-kejadian', {state: 'visible'}); await siap(p);
  }
  sama(await p.evaluate(() => [document.querySelectorAll('.bpt-kejadian').length, document.querySelectorAll('.kj-deret .kj-grafik').length, document.querySelectorAll('.kj-jam .kj-grafik').length, document.querySelectorAll('.kj-tip').length]), [1, 1, 1, 0], 'after five visits');
  sama((await keadaan(p)).url.spbe, UJI, 'the view kept over a visit elsewhere');
  await tutup(p, 'mor3');

  // ---- an SPBE's operator: its own SPBE, no photos
  const cnr = py(`print(frappe.db.get_value("SPBE", {"plant_floor": "PT Chunur"}) or "")`);
  check(cnr.startsWith('SPBE-UJI'), `PT Chunur's gate row is no test SPBE: ${cnr}`);
  isiUji(cnr);
  p = await buka('operator@chunur.test', `/desk/kejadian-gate?tab=lewat&dari=${kemarin}&sampai=${kemarin}`);
  await siap(p);
  check(await tabel(p).locator('.kj-baris').count() === 25, 'operator CNR sees no rows');
  check((await p.innerText('.kj-lembar:not([hidden]) .kj-hanya')) === 'Foto hanya untuk Pertamina', 'operator CNR: the photo line');
  check(await p.locator('.kj-label-spbe').isHidden(), 'operator CNR chooses between one SPBE');
  check(await p.evaluate(() => frappe.boot.workspace_sidebar_item.spbe.items.some(i => i.link_to === 'kejadian-gate')), 'operator CNR has no menu item');
  await tabel(p).locator('.kj-baris').first().click();
  await p.waitForSelector('.modal.show .fio-pasang');
  check((await p.innerText('.modal.show')).includes('Foto hanya untuk Pertamina'), 'operator CNR: the dialog\'s photo line');
  check(!p.foto.length, 'operator CNR asked for photos: ' + p.foto);
  await tutup(p, 'operator CNR');

  // ---- an owner of a BPT only
  p = await buka('pemilik@mebidangro.test', '/desk/kejadian-gate');
  await p.waitForFunction(() => !location.pathname.includes('kejadian-gate'), null, {timeout: 30000}).catch(() => check(false, 'pemilik MBD stays on the page'));
  check(!await p.evaluate(() => Object.values(frappe.boot.workspace_sidebar_item).some(s => s.items?.some(i => i.link_to === 'kejadian-gate'))), 'pemilik MBD has the menu item');
  await tutup(p, 'pemilik MBD');

  // ---- both themes, wide and phone
  for (const tema of ['light', 'dark']) for (const lebar of [1440, 390]) {
    p = await buka('mor3@contoh.test', `/desk/kejadian-gate?spbe=${UJI}&dari=${tambah(hariIni, -29)}&sampai=${hariIni}`, {tema, lebar, sentuh: lebar < 500});
    const siapa = `${tema} ${lebar}`;
    for (const [nama, dari] of [['bulan', null], ['hari', kemarin]]) {
      if (dari) await p.goto(`${WEB}/desk/kejadian-gate?spbe=${UJI}&dari=${dari}&sampai=${dari}`);
      await siap(p);
      await p.evaluate(t => document.documentElement.setAttribute('data-theme', t), tema);
      check(await p.evaluate(() => document.scrollingElement.scrollWidth <= innerWidth), `${siapa} ${nama}: the page scrolls sideways`);
      const tinggi = await p.evaluate(() => document.querySelector('.bpt-kejadian').scrollHeight + 200);
      await p.setViewportSize({width: lebar, height: Math.min(tinggi, 4000)});
      await p.waitForTimeout(400);
      await p.screenshot({path: `${OUT}/kejadian-${nama}-${tema}-${lebar}.png`});
      await p.setViewportSize({width: lebar, height: 900});
    }
    sama(await inset(p), [], `${siapa}: insets`);
    for (const t of ['lewat', 'semua']) {
      await p.click(`.bpt-kejadian [data-tab="${t}"]`); await siap(p);
      check(await p.evaluate(() => document.scrollingElement.scrollWidth <= innerWidth), `${siapa} ${t}: the page scrolls sideways`);
      sama(await inset(p), [], `${siapa} ${t}: insets`);
      if (t === 'lewat') await p.screenshot({path: `${OUT}/kejadian-lewat-${tema}-${lebar}.png`});
    }
    await tutup(p, siapa);
  }
} catch (e) {
  check(false, 'stopped: ' + e.stack.slice(0, 700));
} finally {
  await browser.close();
  py(`frappe.db.delete("Sessions", {"sid": ("in", ${JSON.stringify(sids.length ? sids : ['-'])})}); frappe.db.commit()`);
}
console.log(fails.length ? `kejadian_desk: ${fails.length} gagal` : 'kejadian_desk: lulus');
process.exit(fails.length ? 1 : 0);
