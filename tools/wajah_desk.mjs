// Wajah Gagal in real Desk (env CRAWL_SITE a *.localhost tunggal or test cloud site, BPT_PORT, BPT_BENCH, WAJAH_OUT for stills).
// Needs `bench start` and seed_demo's users. Fills SPBE-UJI3 (MOR 3) and SPBE-UJI1 (MOR 1) with `wajah_gagal.isi_uji` (grey
// pictures; their old rows go first, the new ones stay) and switches Setelan Akses `wajah_gagal` for Pertamina MOR on and back.
//   Administrator: from the menu; photos load, none by a file URL; sort, page, search, filters and counts over all rows; a
//     row by mouse and by keyboard opens the photo, Esc closes and gives the focus back; a failed read is one line.
//   mor3: switch off, no menu item and no page; switch on, its MOR's SPBE only.
//   Light at 1440 and 390 px, dark at 1440: no sideways scroll, no browser calendar. Last line `wajah_desk: lulus`.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = process.env.WAJAH_OUT;
const SITE = process.env.CRAWL_SITE || 'bpt.localhost', WEB = `http://${SITE}:${process.env.BPT_PORT || 8001}`;
const py = code => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(SITE)}, sites_path=".")\nfrappe.connect()\nfrappe.set_user("Administrator")\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = user => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
const saklar = nyala => py(`from bpt import akses
b = {k: set(v) for k, v in akses.baris().items()}
b["Pertamina MOR"].${nyala ? 'add' : 'discard'}("wajah_gagal")
akses._tulis({k: frozenset(v) for k, v in b.items()}); akses.terapkan(); frappe.db.commit(); frappe.clear_cache(); print("ok")`);
const fails = [], check = (ok, what) => { if (!ok) { fails.push(what); console.log('GAGAL ' + what); } };
const sama = (a, b, what) => check(JSON.stringify(a) === JSON.stringify(b), `${what}: ${JSON.stringify(a)}, not ${JSON.stringify(b)}`);
if (OUT) mkdirSync(OUT, {recursive: true});
const awal = py(`from bpt import akses, wajah_gagal
wajah_gagal.isi_uji("SPBE-UJI3"); wajah_gagal.isi_uji("SPBE-UJI1", mor="MOR 1", n=3)
print(int("wajah_gagal" in akses.baris()["Pertamina MOR"]))`) === '1';
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true});

async function buka(user, path, {lebar = 1440, tema = 'light'} = {}) {
  const ctx = await browser.newContext({viewport: {width: lebar, height: 900}});
  await ctx.addCookies([{name: 'sid', value: login(user), url: WEB}]);
  const p = await ctx.newPage();
  p.setDefaultTimeout(30000); p.setDefaultNavigationTimeout(90000);
  p.errs = []; p.url_ = []; p.boleh = null;
  p.on('pageerror', e => p.errs.push('js: ' + e.message));
  p.on('response', r => r.status() >= 400 && !/socket\.io/.test(r.url()) && !p.boleh?.test(r.url()) && p.errs.push(`http ${r.status()} ${r.url()}`));
  p.on('request', r => p.url_.push(r.url()));
  await p.addInitScript(() => { try { localStorage.setItem('bpt_panduan', 'x'); } catch (e) {} });
  await p.goto(WEB + path);
  await p.waitForFunction(() => window.frappe?.csrf_token && frappe.boot?.user);
  await p.evaluate(t => document.documentElement.setAttribute('data-theme', t), tema);
  return p;
}
const siap = async p => {
  await p.waitForTimeout(400); // the filter's debounce
  await p.waitForFunction(() => document.querySelector('.bpt-wajah .kj-tabel :is(.fio-tabel, .fio-kosong)') && !frappe.request.ajax_count);
};
const tutup = async (p, siapa) => { check(!p.errs.length, `${siapa}: ${p.errs.join(' | ').slice(0, 400)}`); await p.context().close(); };
const kolom = (p, n) => p.$$eval(`.bpt-wajah .fio-tabel tbody td:nth-child(${n})`, x => x.map(e => e.innerText.trim()));
const kaki = p => p.innerText('.bpt-wajah .fio-kaki > span');
const total = async p => +(await kaki(p)).split(' dari ')[1];
const pilih = async (p, k, v) => { await p.$eval(`.bpt-wajah [data-saring=${k}]`, (s, v) => { s.value = v; s.dispatchEvent(new Event('change', {bubbles: true})); }, v); await siap(p); };

try {
  let p = await buka('Administrator', '/desk/kejadian-gate');
  await p.locator('.body-sidebar a:has-text("Wajah Gagal")').first().click();
  await siap(p);
  check(p.url().includes('/wajah-gagal'), 'the menu opens the page');
  await pilih(p, 'spbe', 'SPBE-UJI3');
  sama(await kaki(p), '1 sampai 25 dari 30', 'the first page');
  await p.waitForFunction(() => { const i = document.querySelector('.bpt-wajah .kj-mini'); return i?.complete && i.naturalWidth > 0; });
  check(!p.url_.some(u => /\/private\/files\//.test(u)), 'a photo was asked for by its file URL');
  await p.click('.bpt-wajah [data-geser="1"]'); await siap(p);
  sama(await kaki(p), '26 sampai 30 dari 30', 'the second page');
  await p.click('.bpt-wajah [data-urut="1"]'); await siap(p);
  sama(await kaki(p), '1 sampai 25 dari 30', 'sorting goes back to page 1');
  const t = await p.$$eval('.bpt-wajah .kj-buka', x => x.map(e => frappe.datetime.user_to_str(e.innerText)));
  sama(t, [...t].sort(), 'oldest first');
  const banyak = await p.$$eval('.bpt-wajah [data-saring=alasan] option', x => x.map(o => +(o.textContent.match(/\((\d+)\)$/)?.[1] || 0)).reduce((a, b) => a + b));
  sama(banyak, 30, 'the counts per reason add up');
  await pilih(p, 'alasan', 'NOT_LIVE');
  check((await kolom(p, 5)).every(x => x.startsWith('Dikira foto atau layar')), 'the reason filter');
  await p.fill('.bpt-wajah input.cari', 'zzz'); await siap(p);
  sama(await p.innerText('.bpt-wajah .fio-kosong'), 'Tidak ada yang cocok.', 'no match');
  await p.click('.bpt-wajah .bersih'); await siap(p);
  await p.fill('.bpt-wajah input.cari', 'uji1'); await siap(p);
  sama(await total(p), 3, 'the search finds an SPBE');
  await p.click('.bpt-wajah .bersih'); await siap(p);
  // a row by mouse, then by keyboard
  for (const buka_ of [() => p.locator('.bpt-wajah .kj-baris td:nth-child(4)').first().click(), () => p.locator('.bpt-wajah .kj-buka').first().press('Enter')]) {
    await buka_();
    await p.waitForFunction(() => { const i = document.querySelector('.modal.show .wg-foto'); return window.cur_dialog?.display && i?.complete && i.naturalWidth === 640; }); // open, or Esc is lost in the animation
    if (OUT) await p.screenshot({path: `${OUT}/wajah-rinci.png`});
    await p.keyboard.press('Escape');
    await p.waitForFunction(() => !document.querySelector('.modal.show') && document.activeElement?.classList.contains('kj-buka'));
  }
  p.boleh = /wajah_gagal\.daftar/;
  await p.route(/wajah_gagal\.daftar/, r => r.fulfill({status: 500, body: '{}', contentType: 'application/json'}));
  await p.click('.bpt-wajah .wg-segar');
  await p.waitForSelector('.bpt-wajah .kj-galat:not([hidden])');
  check(!await p.locator('.modal.show').count(), 'a dialog on a failed read');
  await p.unroute(/wajah_gagal\.daftar/);
  await p.click('.bpt-wajah .kj-galat button'); await siap(p);
  check(await p.locator('.bpt-wajah .kj-galat').isHidden(), 'the error line stays');
  await tutup(p, 'Administrator');

  for (const [lebar, tema] of [[1440, 'light'], [1440, 'dark'], [390, 'light']]) {
    p = await buka('Administrator', '/desk/wajah-gagal', {lebar, tema}); await siap(p);
    check(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${tema} ${lebar}: scrolls sideways`);
    sama(await p.locator('.bpt-wajah input[type=date]').count(), 0, 'a browser calendar');
    if (OUT) await p.screenshot({path: `${OUT}/wajah-${tema}-${lebar}.png`});
    await tutup(p, `${tema} ${lebar}`);
  }

  saklar(false);
  p = await buka('mor3@contoh.test', '/desk/kejadian-gate');
  await p.waitForSelector('.bpt-kejadian');
  sama(await p.locator('.body-sidebar a:has-text("Wajah Gagal")').count(), 0, 'the menu item with the switch off');
  sama(await p.evaluate(() => fetch('/api/method/bpt.wajah_gagal.daftar').then(r => r.status)), 403, 'the list with the switch off');
  p.errs = p.errs.filter(e => !/wajah_gagal/.test(e));
  await tutup(p, 'mor3 off');
  saklar(true);
  p = await buka('mor3@contoh.test', '/desk/kejadian-gate');
  await p.locator('.body-sidebar a:has-text("Wajah Gagal")').first().click(); await siap(p);
  const situs = await p.$$eval('.bpt-wajah [data-saring=spbe] option', x => x.map(o => o.value));
  check(situs.includes('SPBE-UJI3') && !situs.includes('SPBE-UJI1'), `mor3's SPBEs: ${situs}`);
  check(!(await kolom(p, 3)).some(x => x.startsWith('SPBE-UJI1')), "another MOR's row");
  await tutup(p, 'mor3 on');
} finally {
  saklar(awal);
  await browser.close();
}
if (fails.length) { console.log(`wajah_desk: ${fails.length} gagal`); process.exit(1); }
console.log('wajah_desk: lulus');
