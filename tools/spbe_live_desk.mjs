// SPBE Live in real Desk on bpt.localhost:8001 (Abel 2026-11-30; env CRAWL_SITE names another tunggal site, BPT_PORT another port). Needs
// `bench start` and seed_demo's demo users (CNR, the sample SPBE). Each user signs in like `bench browse` (a session
// deleted at the end), as kendaraan_desk.mjs does.
//   Pertamina: the one SPBE desktop icon and its sidebar (Pantau, Dokumen, Data Master; no stations), shown beside the twin; /desk/spbe-live opens on the map ("Pengawasan
//     SPBE"), ?plant_floor= opens the twin with the SPBE's name; 30 simulated minutes (`_langkah`) keep cylinders flowing to the trucks (no deadlock: the loaded count grows every 5 minutes) and the
//     KPI cards and the scale panel show figures.
//   Administrator on SPBE Ujung Berung (UJBS, real trucks, 2026-12-21): Simulasi truk shows; a pressed Truk bongkar's
//     truck starts at the road (first 10 % of its trip), passes the barrier, sits at its dock after a reload;
//     `bpt.spbe_live.tutup_simulasi` (bench, clock +200 s) closes it and it drives out; Hapus data simulasi asks with a
//     count, deletes the visits (committed; also run before and after) and a Truk muat still coming leaves.
//   Operator CNR (SPBE User): the SPBE icon with SPBE Live first; its own twin at once, no map and no picker with one SPBE
//     (Abel 2026-12-27), Kembali leaves SPBE Live, no Simulasi bar; the home card and Daftar SPBE name only what it has.
//   Laporan SPBE (/desk/laporan-spbe, sample figures): DATA CONTOH, rows per day (the operator: CNR's only), sums that
//     add up, a chart; as Pertamina and Operator CNR.
//   Pemilik MBD (a BPT-only owner): no SPBE icon or sidebar, /desk/spbe-live goes back to the Desk home, no Laporan SPBE and its data is a 403.
// Fails on any dialog, JS error or HTTP 4xx/5xx (but the owner's). Stills to out/spbe_live_*.jpg. Last line
// `spbe_live_desk: lulus`.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'bpt.localhost', PORT = process.env.BPT_PORT || 8001;
const py = (site, code) => {
  try {
    return execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(site)}, sites_path=".")\nfrappe.connect()\n${code}`],
      {cwd: BENCH + '/sites', stdio: ['ignore', 'pipe', 'pipe']}).toString().trim().split('\n').pop();
  } catch (e) {  // the traceback's last lines, not a dump of the buffers
    throw new Error('bench python failed: ' + String(e.stderr || e.message).trim().split('\n').slice(-3).join(' | '));
  }
};
const login = (site, user) => py(site, `from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true, args: ['--use-angle=metal', '--enable-gpu']});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); }, sids = [];
const JAGA = `(() => { if (window.__dialog) return; window.__dialog = [];
  for (const n of ['msgprint', 'throw']) { const o = frappe[n]; frappe[n] = function (...a) { window.__dialog.push(String(a[0]?.message || a[0] || '')); return o.apply(this, a); }; } })()`;

async function open(user, path, {izin4xx = false} = {}) {
  const sid = login(SITE, user);
  sids.push(sid);
  const page = await (await browser.newContext({viewport: {width: 1440, height: 900}})).newPage();
  page.setDefaultNavigationTimeout(60000);
  page.errs = [];
  page.on('pageerror', e => page.errs.push('js: ' + e.message));
  page.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource|Unauthorized|403|404/.test(m.text()) && page.errs.push('console: ' + m.text()));
  page.on('response', r => r.status() >= 400 && !(izin4xx && r.status() < 500) && !/socket\.io/.test(r.url()) && page.errs.push(`http ${r.status()} ${r.url()}`));
  const base = `http://${SITE}:${PORT}`;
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
const ikon = page => page.evaluate(() => (frappe.boot.desktop_icons || []).some(i => i.label === 'SPBE'));
const sidebar = page => page.evaluate(() => (frappe.boot.workspace_sidebar_item?.spbe?.items || []).filter(i => i.type === 'Link').map(i => i.link_to));
// the map: a .spbe-live-host whose shadow root holds peta.js's header
const peta = page => page.waitForFunction(() => [...document.querySelectorAll('.spbe-live-host')].some(h => /Pengawasan SPBE/.test(h.shadowRoot?.querySelector('.net')?.textContent || '')), null, {timeout: 30000});
const keTwin = async page => { await page.goto(`http://${SITE}:${PORT}/desk/spbe-live?plant_floor=${encodeURIComponent('PT Chunur')}`); await page.waitForFunction(() => window.frappe?.boot); await page.evaluate(JAGA); };
const twin = page => page.waitForFunction(() => document.querySelector('.spbe-live-host')?.shadowRoot?.querySelector('.kpi b'), null, {timeout: 30000});
// Laporan SPBE (sample scale recap): DATA CONTOH shown, a row per day for CNR, sums that add up, a chart
async function laporan(user, siapa, hanyaCnr) {
  const page = await open(user, '/desk/laporan-spbe');
  // in SPBE's own menu since 2026-12-25 (one SPBE tile)
  check((await sidebar(page)).includes('laporan-spbe'), `${siapa}: Laporan SPBE is not in the SPBE menu: ${JSON.stringify(await sidebar(page))}`);
  await page.waitForFunction(() => document.querySelectorAll('.laporan-spbe tbody tr').length, null, {timeout: 30000});
  const t = await page.evaluate(() => ({teks: document.querySelector('.laporan-spbe').innerText, sel: [...document.querySelectorAll('.laporan-spbe tbody tr')].map(r => [...r.cells].map(c => c.innerText)), svg: !!document.querySelector('.ls-grafik svg')}));
  check(/DATA CONTOH/.test(t.teks), `${siapa}: Laporan SPBE without DATA CONTOH`);
  check(t.sel.length >= 7 && t.sel[hanyaCnr ? 'every' : 'some'](c => c[1] === 'PT Chunur'), `${siapa}: Laporan SPBE rows: ${t.sel.length} ${JSON.stringify(t.sel[0])}`);
  const n = s => +s.replace(/\./g, '');
  check(t.sel.every(c => n(c[2]) === n(c[3]) + n(c[4]) && n(c[7]) === n(c[4]) - n(c[6])), `${siapa}: Laporan SPBE sums: ${JSON.stringify(t.sel[0])}`);
  check(t.svg, `${siapa}: Laporan SPBE has no chart`);
  // one SPBE: picked already, no "Semua SPBE" (Abel 2026-12-27)
  const saring = await page.evaluate(() => { const s = document.querySelector('.ls-spbe'); return {nilai: s.value, semua: [...s.options].some(o => !o.value)}; });
  check(hanyaCnr ? saring.nilai === 'PT Chunur' && !saring.semua : saring.nilai === '' && saring.semua, `${siapa}: Laporan SPBE picker ${JSON.stringify(saring)}`);
  await page.waitForTimeout(2000);  // frappe-charts draws its lines up from zero
  await page.screenshot({path: OUT + `laporan_spbe_${siapa.split(' ')[0].toLowerCase()}.jpg`, type: 'jpeg', quality: 85});
  await tutup(page, siapa + ' (Laporan SPBE)');
}
// Desk's home grouped BPT / SPBE / Lainnya (brand.bundle.js) when the user has both; the headings and their tiles
const beranda = async (page, siapa, harap) => {
  await page.goto(`http://${SITE}:${PORT}/desk`);
  await page.waitForSelector('.desktop-icon', {timeout: 30000});
  await page.waitForTimeout(1000);
  const seksi = await page.evaluate(() => [...document.querySelectorAll('.bpt-seksi-beranda')].map(h => [h.textContent,
    [...h.nextElementSibling.querySelectorAll(':scope > .desktop-icon')].map(t => t.dataset.id)]));
  check(JSON.stringify(seksi) === JSON.stringify(harap), `${siapa}: home sections ${JSON.stringify(seksi)}`);
  // the "My Home" look (2026-12-20): a greeting, and a figure on the SPBE card (bpt.beranda.angka)
  const sapa = (await page.textContent('.bpt-sapa h1').catch(() => '')) || '';
  check(/^Selamat (pagi|siang|sore|malam)/.test(sapa), `${siapa}: home greeting "${sapa}"`);
  if (await page.$('.desktop-icon[data-id="SPBE"]'))
    await page.waitForSelector('.desktop-icon[data-id="SPBE"] .bpt-angka span', {timeout: 15000})
      .catch(() => fails.push(`${siapa}: no figure on the SPBE card`));
  await page.screenshot({path: OUT + `beranda_${siapa.split(' ')[0].toLowerCase()}.jpg`, type: 'jpeg', quality: 85});
};
const akar = (page, q) => page.evaluate(q => [...document.querySelector('.spbe-live-host').shadowRoot.querySelectorAll(q)].map(e => e.textContent), q);

try {
  // Pertamina
  let page = await open('pertamina@contoh.test', '/desk/spbe-live');
  check(await ikon(page), 'Pertamina has no SPBE icon');
  check(JSON.stringify(await sidebar(page)) === '["spbe-live","cctv-gate","data-kendaraan","kejadian-gate","laporan-spbe","dokumen-spa-lo","master-spbe","master-spbe","master-spbe","SPBE"]', 'Pertamina SPBE sidebar: ' + JSON.stringify(await sidebar(page)));
  await peta(page);
  await page.waitForTimeout(4000);
  await page.screenshot({path: OUT + 'spbe_live_peta.jpg', type: 'jpeg', quality: 85});
  // a show with frappe.route_options null (a direct load or a sidebar click leaves it so): it threw after the list came in,
  // a blank page or "belum bisa dimuat" until a refresh (Abel 2026-12-01)
  const nol = await page.evaluate(async () => { try { await frappe.pages['spbe-live'].ctl.tampil(null); return 'ok'; } catch (e) { return String(e); } });
  check(nol === 'ok', 'SPBE Live with route_options null: ' + nol);
  // a pin dives into its twin under the PERTA PAS mark (Abel 2026-12-01: a loading screen, like BPT Live)
  await page.evaluate(() => [...document.querySelectorAll('.spbe-live-host')[1].shadowRoot.querySelectorAll('.kartu.mor')].find(k => /MOR 3/.test(k.textContent)).click());
  await page.waitForTimeout(2200);
  await page.evaluate(() => { window.__tutup = false; const a = document.querySelectorAll('.spbe-live-host')[2].shadowRoot.querySelector('.awan');
    new MutationObserver(() => { if (a.classList.contains('tutup')) window.__tutup = true; }).observe(a, {attributes: true});
    document.querySelectorAll('.spbe-live-host')[1].shadowRoot.querySelector('.pin').click(); });
  await twin(page);
  await page.waitForTimeout(1500);
  const lewat = await page.evaluate(() => ({tutup: window.__tutup, kini: document.querySelectorAll('.spbe-live-host')[2].shadowRoot.querySelector('.awan').className}));
  check(lewat.tutup && !/tutup/.test(lewat.kini), 'a pin goes into its twin under the mark, then the mark lifts: ' + JSON.stringify(lewat));
  await keTwin(page);
  await twin(page);
  const nama = (await akar(page, '.nm'))[0];
  check(nama === 'PT Chunur' || (await akar(page, 'select option')).includes('PT Chunur'), 'Pertamina: CNR not on SPBE Live: ' + nama);
  // station pins as on the BPT twins (Abel 2026-12-01): numbers 1-7, the name only on hover; the gate's G1 (one gate for
  // in and out since 2026-12-08), its post G2 and the storage tank's T beside them (Abel 2026-12-07)
  const pinNo = await akar(page, '.lbl .n');
  check(pinNo.join() === 'G1,G2,1,2,3,4,5,6,7,T', 'station pins are not G1,G2,1-7,T: ' + pinNo);
  const namaPin = () => page.evaluate(() => [...document.querySelector('.spbe-live-host').shadowRoot.querySelectorAll('.lbl .t')].filter(t => getComputedStyle(t).display !== 'none').map(t => t.textContent));
  check(!(await namaPin()).length, 'station names show without a hover: ' + (await namaPin()));
  await page.locator('.spbe-live-host .lbl .b').nth(4).hover();
  check((await namaPin()).join().startsWith('Pengisian'), 'hovering pin 3 does not show Pengisian: ' + (await namaPin()));
  await page.mouse.move(5, 700);
  let lalu = -1;
  for (let m = 5; m <= 30; m += 5) {  // 30 simulated minutes, 5 at a time
    const u = await page.evaluate(() => { bpt.spbe_live.twin._langkah(300); return bpt.spbe_live.twin._uji(); });
    check(u.stat.dimuat > lalu, `stalled by minute ${m}: ${JSON.stringify(u)}`);
    // the held empty's 6 s release valve (twin_spbe.js) may let a rare one through; more means the admission is off
    check(u.stat.kosongLewat <= u.stat.dimuat * 0.01, `empty cylinders went past filling into the leak test by minute ${m}: ${u.stat.kosongLewat}`);
    check(u.tanpaSegel === 0, `unsealed cylinders on the load lines at minute ${m}: ${u.tanpaSegel}`);
    lalu = u.stat.dimuat;
    // a fill operator turns about four times per cylinder (~12 rad); spinning back and forth (the glitch) is far more
    if (m === 30) check(u.stat.putarIsi / u.stat.dimuat < 20, `fill operators turn too much: ${(u.stat.putarIsi / u.stat.dimuat).toFixed(1)} rad per loaded cylinder`);
    if (process.env.SPBE_JEJAK) console.log(m, JSON.stringify({loop: u.loop, keadaan: u.keadaan, pengisi: u.pengisi, pesan: u.pesan, operator: u.operator, masuk: u.masuk, keluar: u.keluar, truk: u.truk, dimuat: u.stat.dimuat, putarIsi: Math.round(u.stat.putarIsi), tungguMaks: Math.round(u.stat.tungguMaks), tungguLama: u.stat.tungguLama, kosongLewat: u.stat.kosongLewat}));
  }
  console.log('30 simulated minutes: loaded', lalu);
  check(lalu > 600, 'fewer than 20 a minute reach the trucks: ' + lalu);
  // every truck goes through the gate (Abel 2026-12-07): in and out keep pace
  const gt = await page.evaluate(() => bpt.spbe_live.twin._uji().stat);
  check(gt.masukGate >= 5 && Math.abs(gt.masukGate - gt.keluarGate) <= 2, 'trucks do not pass the gate: ' + JSON.stringify({masuk: gt.masukGate, keluar: gt.keluarGate}));
  await page.waitForTimeout(1500);
  const kpi = await akar(page, '.kpi b'), skala = await akar(page, '.tb td');
  check(kpi.length === 7 && +kpi[3].replace(/\./g, '') > 0 && /kg$/.test(kpi[6]), 'KPIs: ' + kpi);
  check((await akar(page, '.gerbang .kepala')).length === 3, 'no Gate panel: ' + (await akar(page, '.gerbang .kepala')));
  check(skala.some(t => /kg$/.test(t)), 'scale panel shows no reading: ' + skala);
  // Kembali pressed fast, three times on the twin (Abel 2026-12-01): one level each, queued behind the flight under way
  // (they were dropped or restarted the flight home), so the third leaves SPBE Live
  for (let i = 0; i < 3; i++) {
    await page.evaluate(() => [...document.querySelectorAll('.spbe-live-host')].find(h => h.shadowRoot?.querySelector('.kembali'))?.shadowRoot.querySelector('.kembali').click());
    await page.waitForTimeout(150);
  }
  await page.waitForFunction(() => !location.pathname.startsWith('/desk/spbe-live'), null, {timeout: 15000}).catch(() => {});
  check(!(await page.evaluate(() => location.pathname)).startsWith('/desk/spbe-live'), 'three fast Kembali presses on the twin did not leave SPBE Live: ' + (await page.evaluate(() => location.pathname)));
  await page.screenshot({path: OUT + 'spbe_live_pertamina.jpg', type: 'jpeg', quality: 85});
  await beranda(page, 'Pertamina', [['BPT', ['BPT', 'Laporan', 'Alokasi']], ['SPBE', ['SPBE']]]);
  await tutup(page, 'Pertamina');
  await laporan('pertamina@contoh.test', 'Pertamina', false);

  // real trucks (2026-12-21): Administrator on SPBE Ujung Berung (UJBS, spbe_live.DATA_ASLI) presses Simulasi truk; the
  // truck drives in from the road's start, parks; a reload puts it at its dock at once; closed by the cron's
  // tutup_simulasi it drives out; Hapus data simulasi deletes the visits and a simulated truck still inside leaves
  const hapusSim = () => py(SITE, `frappe.set_user("Administrator")
from bpt.spbe_live import hapus_simulasi
print(hapus_simulasi("UJBS")["dihapus"])`);
  hapusSim();
  const UJBS = `http://${SITE}:${PORT}/desk/spbe-live?plant_floor=${encodeURIComponent('SPBE Ujung Berung')}`;
  const asli = page => page.evaluate(() => bpt.spbe_live.twin?._asli?.());
  // the Simulasi bar sits in the UI overlay's shadow root: {hidden, ket}
  const simLihat = page => page.evaluate(() => { const s = [...document.querySelectorAll('.spbe-live-host')].map(h => h.shadowRoot?.querySelector('.hapus')?.closest('.sim')).find(Boolean); return s ? {hidden: s.hidden, ket: s.querySelector('.ket').textContent} : null; });
  const simTunggu = async (page, cek, ms) => { for (const akhir = Date.now() + ms; Date.now() < akhir; await page.waitForTimeout(250)) { const s = await simLihat(page); if (s && cek(s)) return true; } return false; };
  const tunggu = async (page, cek, ms, langkah = 0) => {
    for (const akhir = Date.now() + ms; Date.now() < akhir; await page.waitForTimeout(250)) {
      if (langkah) await page.evaluate(s => bpt.spbe_live.twin?._langkah(s), langkah);
      const a = await asli(page);
      const r = a && cek(a);
      if (r) return r;
    }
    return null;
  };
  const tekan = async (page, flow) => {
    await page.locator('.sim .buat').click();
    await page.locator(`.sim .menu [data-flow="${flow}"]`).click();
    if (!(await simTunggu(page, s => /simulasi dibuat/.test(s.ket), 15000))) fails.push(`Simulasi ${flow}: no confirmation: ` + JSON.stringify(await simLihat(page)));
    return py(SITE, `print(frappe.get_all("Kunjungan SPBE", filters={"spbe": "UJBS", "simulasi": 1, "flow": ${JSON.stringify(flow)}}, pluck="name", order_by="creation desc", limit=1)[0])`);
  };
  page = await open('Administrator', '/desk');
  await page.goto(UJBS);
  await page.waitForFunction(() => window.frappe?.boot);
  await page.evaluate(JAGA);
  await twin(page);
  check(await simTunggu(page, s => !s.hidden, 20000),
    'Administrator on UJBS: no Simulasi buttons');
  check((await asli(page))?.aktif, 'UJBS twin is not in real-data mode: ' + JSON.stringify(await asli(page)));
  // where each arriving truck is first seen, noted in the page: `tekan` starts a Python process after the press, and on a
  // busy Mac the truck is nearly at the gate by the time it answers (failed 2026-12-25 and 26, f 0.79 and 0.91)
  await page.evaluate(() => { const w = window.__awal = {};
    setInterval(() => { for (const t of bpt.spbe_live.twin?._asli?.()?.truk || []) if (t.kunj && t.keadaan === 'datang') w[t.kunj] ??= {...t}; }, 50); });
  const id = await tekan(page, 'RECEIVING');
  let datang = null;
  for (const akhir = Date.now() + 20000; !datang && Date.now() < akhir; await page.waitForTimeout(250)) datang = await page.evaluate(id => window.__awal[id] || null, id);
  check(datang && datang.f < 0.1, 'the simulated truck did not start at the road: ' + JSON.stringify(datang));
  await page.screenshot({path: OUT + 'spbe_live_sim.jpg', type: 'jpeg', quality: 85});
  const diGerbang = await tunggu(page, a => a.truk.find(t => t.kunj === id && !['luar', 'datang', 'gerbangMasuk'].includes(t.keadaan)), 20000, 5);
  check(diGerbang, 'the simulated truck did not pass the barrier: ' + JSON.stringify((await asli(page))?.truk));
  await tunggu(page, a => a.truk.find(t => t.kunj === id && t.keadaan === 'parkir'), 20000, 5);
  await page.reload();
  await page.waitForFunction(() => window.frappe?.boot);
  await page.evaluate(JAGA);
  await twin(page);
  const dok = await tunggu(page, a => a.truk.find(t => t.kunj === id), 20000);
  check(dok && dok.keadaan === 'parkir' && dok.tampak, 'after a reload the simulated truck is not at its dock: ' + JSON.stringify(dok));
  // the cron closes a simulated visit after 180 s: run it with the clock moved on
  check(py(SITE, `from frappe.utils import now_datetime, add_to_date
from bpt.spbe_live import tutup_simulasi
print(tutup_simulasi(add_to_date(now_datetime(), seconds=200)))`) === '1', 'tutup_simulasi closed no visit');
  const keluar = await tunggu(page, a => a.truk.find(t => t.kunj === id && ['pergi', 'gerbangKeluar', 'jauh'].includes(t.keadaan)) || !a.truk.some(t => t.kunj === id), 40000, 2);
  check(keluar, 'the closed visit\'s truck did not leave: ' + JSON.stringify((await asli(page))?.truk));
  const id2 = await tekan(page, 'DISPATCH');
  check(await tunggu(page, a => a.truk.some(t => t.kunj === id2) || a.antre.DISPATCH.includes(id2), 20000), 'the second simulated truck never came');
  await page.locator('.sim .hapus').click();
  await page.waitForSelector('.modal.show .btn-primary', {timeout: 10000});
  check(/kunjungan simulasi/.test(await page.textContent('.modal.show .modal-body')), 'Hapus asks without a count: ' + await page.textContent('.modal.show .modal-body'));
  await page.click('.modal.show .btn-primary');
  if (!(await simTunggu(page, s => /kunjungan simulasi dihapus/.test(s.ket), 15000))) fails.push('Hapus data simulasi: no confirmation: ' + JSON.stringify(await simLihat(page)));
  const bersih = await tunggu(page, a => !a.truk.some(t => [id, id2].includes(t.kunj)) && !a.antre.DISPATCH.includes(id2) && a, 40000, 5);
  check(bersih, 'a simulated truck stayed after Hapus: ' + JSON.stringify((await asli(page))?.truk));
  check(py(SITE, `print(frappe.db.count("Kunjungan SPBE", {"spbe": "UJBS", "simulasi": 1}))`) === '0', 'simulated visits left after Hapus');
  await tutup(page, 'Administrator (UJBS)');

  // the sample SPBE's operator
  page = await open('operator@chunur.test', '/desk/spbe-live');
  check(await ikon(page), 'Operator CNR has no SPBE icon');
  check((await sidebar(page))[0] === 'spbe-live', 'Operator CNR: SPBE Live is not first in SPBE: ' + JSON.stringify(await sidebar(page)));
  await twin(page);  // no ?plant_floor=: one SPBE opens its twin
  check((await akar(page, '.nm'))[0] === 'PT Chunur', 'Operator CNR: not its SPBE');
  check(await page.evaluate(() => ![...document.querySelectorAll('.spbe-live-host')].some(h => /Pengawasan SPBE/.test(h.shadowRoot?.textContent || ''))), 'Operator CNR: the map was drawn');
  check(!(await akar(page, 'select')).length, 'Operator CNR sees an SPBE picker');
  // CNR is not a real-data SPBE and the operator may not simulate: no Simulasi bar
  check((await simLihat(page))?.hidden !== false, 'Operator CNR sees the Simulasi buttons');
  await page.screenshot({path: OUT + 'spbe_live_operator.jpg', type: 'jpeg', quality: 85});
  await page.evaluate(() => [...document.querySelectorAll('.spbe-live-host')].find(h => h.shadowRoot?.querySelector('.kembali'))?.shadowRoot.querySelector('.kembali').click());
  await page.waitForFunction(() => !location.pathname.startsWith('/desk/spbe-live'), null, {timeout: 15000}).catch(() => fails.push('Operator CNR: Kembali did not leave SPBE Live'));
  await page.goto(`http://${SITE}:${PORT}/desk`);
  await page.waitForSelector('.desktop-icon[data-id="SPBE"] .icon-subtitle', {timeout: 30000});
  await page.waitForTimeout(1000);
  const kartu = await page.textContent('.desktop-icon[data-id="SPBE"] .icon-subtitle');
  check(/^Twin, SPA\/LO, kunjungan truk$/.test(kartu.trim()), 'Operator CNR: the SPBE card says "' + kartu + '"');
  await page.goto(`http://${SITE}:${PORT}/desk/plant-floor?sidebar=SPBE`);
  await page.waitForFunction(() => window.cur_list?.page?.fields_dict?.bpt_jenis && window.cur_list.bpt_sisi, null, {timeout: 30000}).catch(() => {});
  const df = await page.evaluate(() => ({sisi: cur_list.bpt_sisi, saring: cur_list.page.fields_dict.bpt_jenis.$wrapper.is(':visible'), nilai: cur_list.page.fields_dict.bpt_jenis.get_value(), kosong: cur_list.get_no_result_message()}));
  check(df.sisi === 'SPBE' && !df.saring && df.nilai === 'SPBE' && /Belum ada SPBE/.test(df.kosong), 'Daftar SPBE: ' + JSON.stringify(df));
  await tutup(page, 'Operator CNR');
  await laporan('operator@chunur.test', 'Operator CNR', true);

  // a BPT-only owner: no icon, the page sends it back to the Desk home (Abel 2026-12-01: no "not found" page)
  page = await open('pemilik@mebidangro.test', '/desk', {izin4xx: true});
  check(!(await ikon(page)), 'the BPT owner has the SPBE icon');
  await beranda(page, 'Pemilik MBD', []);
  await page.goto(`http://${SITE}:${PORT}/desk/spbe-live`);
  await page.waitForTimeout(3000);
  const teks = await page.evaluate(() => document.querySelector('.page-container:not([style*="display: none"]) .page-content, .page-container:not([style*="display: none"])')?.innerText || '');
  check(new URL(page.url()).pathname === '/desk' && !(await page.$('.spbe-live-host')), 'the BPT owner opened SPBE Live: ' + page.url() + ' ' + teks.slice(0, 120));
  await page.goto(`http://${SITE}:${PORT}/desk/laporan-spbe`);
  await page.waitForTimeout(3000);
  check(!(await page.$('.laporan-spbe tbody tr')), 'the BPT owner opened Laporan SPBE');
  // its module is Desk, which every user has: peran.boot drops it for a user with no SPBE feature
  check(!(await page.evaluate(() => 'spbe' in (frappe.boot.workspace_sidebar_item || {}))), 'the BPT owner got the SPBE sidebar');
  const api = await page.evaluate(() => fetch('/api/method/bpt.spbe_laporan.data', {headers: {'X-Frappe-CSRF-Token': frappe.csrf_token}}).then(r => r.status));
  check(api === 403, 'the BPT owner read bpt.spbe_laporan.data: HTTP ' + api);
  await tutup(page, 'Pemilik MBD');
} finally {
  await browser.close();
  try { py(SITE, `frappe.set_user("Administrator")\nfrom bpt.spbe_live import hapus_simulasi\nprint(hapus_simulasi("UJBS")["dihapus"])`); } catch (e) { console.log('cleanup of UJBS simulated visits failed: ' + e.message); }
  for (const sid of sids) py(SITE, `from frappe.sessions import delete_session\ndelete_session(${JSON.stringify(sid)}, reason="spbe_live_desk.mjs")\nfrappe.db.commit(); print("ok")`);
}
console.log(fails.length ? 'FAIL\n- ' + fails.join('\n- ') : 'spbe_live_desk: lulus');
process.exitCode = fails.length ? 1 : 0;
