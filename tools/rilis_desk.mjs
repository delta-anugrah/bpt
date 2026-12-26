// The Lokasi page's Rilis PC SPBE tab (`?tab=rilis`) with many releases, in real Desk (2026-12-23). Needs `bench start` and a mode
// sumber dev site, like bengkel_dua_desk.mjs (env CRAWL_SITE, BPT_PORT, BPT_BENCH, BPT_CHROME). It stores nothing but
// Administrator's session (deleted at the end): `bpt.rilis.daftar`, `daftar_tag` and `bpt.bengkel.daftar` are answered
// here with 42 made-up releases and one PT with three PCs, and any POST but `daftar_tag` is refused and recorded.
// Checks: on top the newest 5, the default and the installed versions, the rest behind "Tampilkan versi lama (N)";
// each status's buttons; the status filter and the version search, which survive a redraw; the confirm of Tarik (No);
// a short list has no filter row; the Atur and Ambil rilis dropdowns hold only versions the server can take; nothing
// wider than the screen at 1440 and 390 px. Stills out/rilis_*.jpg, last line `rilis_desk: lulus`.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'cloud.localhost', PORT = process.env.BPT_PORT || '8001';
if (!SITE.endsWith('.localhost')) { console.log(`rilis_desk: ${SITE} is not a *.localhost site`); process.exit(1); }
const py = code => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe, json\nfrappe.init(site=${JSON.stringify(SITE)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
if (py('from bpt.replikasi import mode\nprint(mode())') !== 'sumber') { console.log(`rilis_desk: ${SITE} is not mode sumber`); process.exit(1); }

// 0.1.42 (newest) .. 0.1.1: 42 and 41 Uji (42's bundle still missing), every 4th Ditarik, the rest Siap
const status = n => n > 40 ? 'Uji' : n % 4 === 0 ? 'Ditarik' : 'Siap';
const RILIS = Array.from({length: 42}, (_, i) => 42 - i).map(n => ({
  nama: `spbe-gate-0.1.${n}`, produk: 'spbe-gate', versi: `0.1.${n}`, jenis: 'SPBE', status: status(n), tag: `v0.1.${n}`, ukuran: 1,
  creation: `2026-12-${String(1 + Math.floor(n / 2)).padStart(2, '0')} 10:00:00`, berkas: n === 42 ? '' : 'rilis/x.tar.gz'}));
const pc = (nama, versi_app, versi_tujuan = '', st = 'Aktif') => ({nama, jenis: 'SPBE', status: st, versi_app, versi_tujuan,
  update_otomatis: 1, terakhir_lapor: null, spbe: 'UJIR'});
const PT = 'PT Uji Rilis';
const SITUS = {jenis: 'SPBE', plant_floor: PT, lokasi: PT, company: PT, singkatan: 'UJR', kode: 'UJIR', gerbang: 'UJIR', kota: 'Bandung', mor: 3,
  paket: 'Max', dibuat: '2026-12-01 10:00:00', nonaktif: 0, pemilik: [], operator: [],
  pc: [pc('PL-1', '0.1.22', 'spbe-gate-0.1.18'), pc('PL-2', '0.1.22'), pc('PL-3', '0.1.9', '', 'Dicabut')]};
let rilis = RILIS;
const jawab = {
  'bpt.bengkel.daftar': () => ({bengkel: [], situs_spbe: [SITUS], terdaftar: [], pc_aktif: true, pc_spbe: [],
    spbe: [{nama: 'UJIR', plant_floor: PT}]}),
  'bpt.rilis.daftar': () => ({rilis, bawaan: {'spbe-gate': 'spbe-gate-0.1.30'}, jeda: 0, jendela: {mulai: '02:00', selesai: '04:45'}, token: true}),
  // 43 new, 42 stored without its bundle, 41 stored, 0.0.9 never pulled and below the newest stored
  'bpt.rilis.daftar_tag': () => [{tag: 'v0.1.43', sudah: 0}, {tag: 'v0.0.9', sudah: 0}, {tag: 'v0.1.42', sudah: 1}, {tag: 'v0.1.41', sudah: 1}],
};

mkdirSync(OUT, {recursive: true});
const sid = py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True  # the bench's own session: no OTP on the cloud (replikasi/akun.py)
frappe.local.login_manager.login_as("Administrator"); frappe.db.commit(); print(frappe.session.sid)`);
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); };
const sama = (a, b, what) => check(JSON.stringify(a) === JSON.stringify(b), `${what}: ${JSON.stringify(a)}, expected ${JSON.stringify(b)}`);
const base = `http://${SITE}:${PORT}`, errs = [], tulis = [];
try {
  const ctx = await browser.newContext({viewport: {width: 1440, height: 1000}});
  const page = await ctx.newPage();
  page.setDefaultTimeout(20000);
  page.setDefaultNavigationTimeout(60000);
  page.on('pageerror', e => errs.push('js: ' + e.message));
  await page.route(/\/api\/method\/bpt\.(rilis|bengkel|perangkat)\./, r => {
    const nama = new URL(r.request().url()).pathname.split('/').pop();
    if (jawab[nama]) return r.fulfill({json: {message: jawab[nama]()}});
    tulis.push(nama);
    return r.fulfill({status: 417, json: {}});
  });
  await page.goto(`${base}/app?sid=${sid}`);
  const akar = '.page-container[data-page-route="bengkel"] .bpt-bengkel', panel = akar + ' .rilis';
  const buka = async (q = '') => {
    await page.goto(base + '/desk/bengkel' + (q || '?tab=rilis'));
    await page.waitForSelector(q ? akar + ' .pt-detail' : panel + ' tr[data-versi]');
  };
  const versi = () => page.locator(panel + ' tr[data-versi]').evaluateAll(b => b.map(e => Number(e.dataset.versi.split('.')[2])));
  const tombol = n => page.locator(`${panel} tr[data-versi="0.1.${n}"] .aksi button`).allTextContents();
  const lipat = page.locator(panel + ' [data-a="rilis-lama"]');
  const muat = async nama => {  // nothing sticks out of the screen, then a still
    const lebar = await page.evaluate(s => [...document.querySelectorAll(s + ', ' + s + ' *')].filter(e => e.offsetParent && e.getBoundingClientRect().right > innerWidth + 1).length, panel);
    check(!lebar, `${nama}: ${lebar} elements wider than the screen`);
    await page.screenshot({path: `${OUT}rilis_${nama}.jpg`, quality: 80, fullPage: true});
  };

  // 1. what matters on top, the rest folded
  await buka();
  const ATAS = [42, 41, 40, 39, 38, 30, 22];
  sama(await versi(), ATAS, 'the folded list');
  sama(await lipat.textContent(), 'Tampilkan versi lama (35) ▾', 'the toggle');
  sama(await tombol(42), ['Tarik'], 'Uji without its bundle');
  sama(await tombol(41), ['Jadikan Siap', 'Tarik'], 'Uji');
  sama(await tombol(40), [], 'Ditarik');
  sama(await tombol(39), ['Jadikan bawaan', 'Terapkan ke semua', 'Tarik'], 'Siap');
  sama(await tombol(30), ['Terapkan ke semua', 'Tarik'], 'the default');
  check((await page.locator(`${panel} tr[data-versi="0.1.30"]`).textContent()).includes('bawaan'), 'the default has no chip');
  check((await page.locator(`${panel} tr[data-versi="0.1.22"]`).textContent()).includes('terpasang di 2 PC'), 'the installed version has no chip');
  await muat('1440');

  // 2. unfold, fold
  await lipat.click();
  sama((await versi()).length, 42, 'the unfolded list');
  sama((await versi()).slice(0, 7), ATAS, 'the top rows moved');
  sama(await lipat.textContent(), 'Sembunyikan versi lama (35) ▴', 'the unfolded toggle');
  await muat('1440_semua');
  await lipat.click();

  // 3. filter and search; going to the PT list and back keeps them
  await page.selectOption(panel + ' .status-rilis', 'Ditarik');
  sama(await versi(), [40, 36, 32, 28, 24], 'the Ditarik filter');
  await page.selectOption(panel + ' .status-rilis', 'Semua');
  await page.fill(panel + ' .cari-rilis', 'v0.1.1');
  await page.click(akar + ' [data-tab=""]');
  await page.waitForSelector(akar + ' .pt-baris');
  check(!await page.locator(panel).isVisible(), 'the panel shows on the PT list');
  await page.fill(akar + ' input.cari', 'uji');
  await page.click(akar + ' [data-tab="rilis"]');
  sama(await versi(), [19, 18, 17, 16, 15, 14, 13, 12, 11, 10, 1], 'the search');
  sama(await lipat.count(), 0, 'the search has a toggle');
  await page.fill(panel + ' .cari-rilis', '9.9');
  check((await page.locator(panel).textContent()).includes('Tidak ada versi yang cocok.'), 'no text for an empty search');
  await page.fill(panel + ' .cari-rilis', '');

  // 4. an old release's action still asks first; "No" sends nothing
  await lipat.click();
  await page.click(`${panel} tr[data-versi="0.1.3"] [data-a="rilis-tarik"]`);
  const tanya = page.locator('.modal.show', {hasText: 'Tarik 0.1.3?'});
  await tanya.waitFor();
  await tanya.locator('button:has-text("No")').click();
  await tanya.waitFor({state: 'detached'}).catch(() => {});
  sama(tulis, [], 'calls sent');

  // the update window is set here since 2026-12-26: the dialog holds the stored one, closing it sends nothing
  await page.click(panel + ' [data-a="rilis-jendela"]');
  await page.locator('.modal.show input[data-fieldname="mulai"]').waitFor();
  sama(await page.locator('.modal.show input[type="text"]').evaluateAll(i => i.map(e => e.value)), ['02:00', '04:45'], 'the window dialog');
  await page.screenshot({path: `${OUT}rilis_jendela.jpg`, quality: 80});
  // Bootstrap ignores Esc while the dialog still fades in
  await page.waitForFunction(() => { const m = document.querySelector('.modal.show'); return m && getComputedStyle(m).opacity === '1' && window.jQuery(m).data('bs.modal')?._isTransitioning === false; });
  await page.keyboard.press('Escape');
  await page.locator('.modal.show').waitFor({state: 'detached'}).catch(() => {});
  sama(tulis, [], 'calls sent by the window dialog');

  // 5. Ambil rilis: only a newer one, and the stored one that lacks its bundle
  const pilihan = async () => page.locator('.modal.show select option').evaluateAll(o => o.map(e => e.textContent.trim()));
  await page.click(panel + ' [data-a="rilis-ambil"]');
  await page.locator('.modal.show select').waitFor();
  sama(await pilihan(), ['v0.1.43', 'v0.1.42 (ambil ulang bundel)'], 'the Ambil rilis dropdown');

  // 6. 390 px
  await page.setViewportSize({width: 390, height: 1300});
  await buka();
  sama(await versi(), ATAS, 'the folded list at 390 px');
  await muat('390');
  await lipat.click();
  await muat('390_semua');

  // 7. Atur: Siap versions from the installed one up, and the stored target
  await page.setViewportSize({width: 1440, height: 1000});
  await buka('?pt=' + encodeURIComponent(PT));
  check(!await page.locator(panel).isVisible(), 'the panel shows in the PT view');
  await page.click(`${akar} [data-a="pc-atur"][data-pc="PL-1"]`);
  await page.locator('.modal.show select').waitFor();
  const siap = RILIS.filter(r => r.status === 'Siap' && (Number(r.versi.slice(4)) >= 22 || r.versi === '0.1.18')).map(r => r.versi);
  sama(await pilihan(), ['Ikut bawaan', ...siap], 'the Atur dropdown');
  sama(await page.locator('.modal.show select').inputValue(), '0.1.18', 'the Atur default');

  // 8. a short list needs no filter
  rilis = RILIS.slice(0, 4);
  await buka();
  sama(await versi(), [42, 41, 40, 39], 'the short list');
  check(!await page.locator(panel + ' .saring-rilis').isVisible(), 'a short list shows the filter row');
  check(!errs.length, errs.join(' | ').slice(0, 1500));
} catch (e) {
  fails.push('exception: ' + (e.stack || e.message).slice(0, 600));
} finally {
  await browser.close();
  py(`frappe.db.delete("Sessions", {"sid": ${JSON.stringify(sid)}}); frappe.db.commit()`);
}
if (fails.length) { console.log('rilis_desk: GAGAL\n- ' + fails.join('\n- ')); process.exit(1); }
console.log('rilis_desk: lulus');
