// The tables' Unduh button and sideways scroll in real Desk (Abel 2026-12-23), as mor3 and Administrator on a mode tunggal
// site with seed_demo's users and some SPBE data (bpt.spbe.isi_uji). At 1280, 768 and 390 px: the button is on screen,
// the page never grows wider than the window, a wide table scrolls inside its own box with that box's bottom (the
// scrollbar) reachable on screen; then an Excel and a PDF of each screen's and script report's report really download (first bytes PK / %PDF), and
// no person is called driver or pengemudi. Fails on a JS error or HTTP 4xx/5xx. Last line `unduh_desk: lulus`.
// Usage: WEB=http://bpt.localhost:8001 node tools/unduh_desk.mjs. UNDUH_USER and
// UNDUH_HALAMAN (comma lists, part of a page name) run one part, so parts can run side by side. Stills to out/unduh_*.png.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync, readFileSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'bpt.localhost', WEB = process.env.WEB || `http://${SITE}:8001`;
// parts run side by side sign the same user in at once: MariaDB's 1020 then, so try again
const login = (user, sisa = 6) => { try { return masuk(user); } catch (e) { if (!sisa) throw e; return login(user, sisa - 1); } };
const masuk = (user) => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe
frappe.init(site=${JSON.stringify(SITE)}, sites_path=".")
frappe.connect()
from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`],
  {cwd: BENCH + '/sites', stdio: ['ignore', 'pipe', 'pipe']}).toString().trim().split('\n').pop();
mkdirSync(OUT, {recursive: true});
const fails = [], check = (ok, what) => { if (!ok) { fails.push(what); console.log('GAGAL ' + what); } };
// the seeded test SPBE (tools/kejadian_desk.mjs, bpt.kejadian.isi_uji) over its 30 days: a page without rows shows no table
const mundur = (n) => new Date(Date.now() - n * 864e5).toLocaleDateString('en-CA', {timeZone: 'Asia/Jakarta'});
const KEJADIAN = `kejadian-gate?spbe=SPBE-UJI3&dari=${mundur(29)}&sampai=${mundur(0)}`;
const HALAMAN = ['laporan-spbe', 'data-kendaraan', KEJADIAN, 'dokumen-spa-lo', 'master-spbe?tab=perusahaan', 'master-spbe?tab=kendaraan', 'master-spbe?tab=awak'];
const PANTAU = `pantau-spbe?spbe=SPBE-UJI3&tanggal=${mundur(1)}&tab=periksa`;  // System Manager only
const LAPORAN = ['query-report/Rekap Harian', 'query-report/Status Stasiun'];
const pilih = (a) => a.filter(h => !process.env.UNDUH_HALAMAN || process.env.UNDUH_HALAMAN.split(',').some(x => h.includes(x)));
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined});

async function jalan(user) {
  const ctx = await browser.newContext({acceptDownloads: true});
  await ctx.addCookies([{name: 'sid', value: login(user), url: WEB}]);
  const p = await ctx.newPage();
  p.setDefaultTimeout(10000); p.setDefaultNavigationTimeout(30000);
  let di = '';
  // frappe-charts removes its svg twice when a resize lands in its animation (Frappe's bug, also on main): not ours
  p.on('pageerror', e => /'removeChild' on 'Node'/.test(e.message) || check(false, `${user} ${di}: js ${e.message}`));
  p.on('response', r => r.status() >= 400 && !/socket\.io|bpt\.unduh\.buat/.test(r.url()) && check(false, `${user} ${di}: ${r.status()} ${r.url()}`));
  for (const h of pilih([...HALAMAN, ...(user === 'Administrator' ? [PANTAU] : [])])) {
    di = h;
    for (const lebar of [1280, 768, 390]) {
      await p.setViewportSize({width: lebar, height: 800});
      await p.goto(`${WEB}/desk/${h}`);  // a fresh load: Desk picks the folded sidebar then
      const mor = p.locator('.f-mor:visible');  // an Administrator starts on another MOR, with no crews
      if (h.startsWith('master') && await mor.waitFor({timeout: 15000}).then(() => true, () => false)) {
        await mor.locator('option[value="MOR 3"]').waitFor({state: 'attached'});
        if (await mor.inputValue() !== 'MOR 3') await mor.selectOption('MOR 3');
      }
      const ada = await p.locator('table.fio-tabel:visible').first().waitFor({timeout: 30000}).then(() => true, () => false);
      if (!ada) { check(false, `${user} ${h} ${lebar}: no table`); continue; }
      await p.waitForTimeout(500);
      const u = await p.evaluate(() => {
        const g = [...document.querySelectorAll('.fio-gulir')].find(x => x.offsetParent && x.querySelector('table')), t = g.querySelector('table');
        const b = [...document.querySelectorAll('.bpt-unduh > button')].find(x => x.offsetParent)?.getBoundingClientRect();
        g.scrollIntoView({block: 'end'});
        const r = g.getBoundingClientRect();
        g.scrollLeft = 9999; g.scrollTop = 200;
        const th = t.querySelector('th').getBoundingClientRect();
        const o = {hal: document.scrollingElement.scrollWidth, tombol: b && [b.left, b.right], tinggi: r.height, bawah: r.bottom,
          geser: g.scrollLeft, lebih: g.scrollWidth - g.clientWidth, kepala: Math.abs(th.top - r.top)};
        g.scrollLeft = g.scrollTop = 0; document.querySelector('.bpt-unduh')?.scrollIntoView({block: 'center'});
        return o;
      });
      check(u.hal <= lebar, `${user} ${h} ${lebar}: page ${u.hal} px wide`);
      check(u.tombol && u.tombol[0] >= 0 && u.tombol[1] <= lebar, `${user} ${h} ${lebar}: Unduh off screen ${u.tombol}`);
      check(u.tinggi <= 800 && u.bawah <= 802, `${user} ${h} ${lebar}: scrollbar off screen ${JSON.stringify(u)}`);
      check(u.lebih <= 0 || u.geser > 0, `${user} ${h} ${lebar}: no sideways scroll`);
      check(u.kepala <= 3, `${user} ${h} ${lebar}: header not sticky ${u.kepala}`);
      if (user === 'mor3@contoh.test') await p.screenshot({path: `${OUT}unduh_${h.replace(/\W+/g, '-')}_${lebar}.png`});
    }
    for (const f of ['xlsx', 'pdf']) {
      let d = null;
      for (let k = 0; k < 8 && !d; k++) {  // one PDF at a time per site: a part running beside this one may hold it
        await p.locator('.bpt-unduh:visible > button', {hasText: 'Unduh'}).click();
        const menu = await p.locator(`.bpt-unduh:visible [data-format=${f}]`).boundingBox();
        check(menu && menu.x >= 0 && menu.x + menu.width <= 390, `${user} ${h}: menu off screen`);
        const unduhan = p.waitForEvent('download', {timeout: 60000}).catch(() => null);
        const jawab = p.waitForResponse(/bpt\.unduh\.buat/, {timeout: 60000}).catch(() => null);
        await p.locator(`.bpt-unduh:visible [data-format=${f}]`).click();
        if (h === 'data-kendaraan') await p.locator('.modal.show .btn-modal-primary', {hasText: 'Unduh'}).click();  // the period, as offered
        const r = await jawab;
        if (r?.status() === 417 && /PDF lain/.test(await r.text())) { await p.waitForTimeout(1500); continue; }
        d = await unduhan;
        break;
      }
      if (!d) { check(false, `${user} ${h}: no ${f}`); continue; }
      const jalur = `${OUT}unduh_${user.split('@')[0]}_${h.replace(/\W+/g, '-')}.${f}`;
      await d.saveAs(jalur);
      check(readFileSync(jalur).subarray(0, 4).toString('latin1') === (f === 'pdf' ? '%PDF' : 'PK\x03\x04'), `${user} ${h}: bad ${f}`);
      check(d.suggestedFilename().endsWith('.' + f), `${user} ${h}: name ${d.suggestedFilename()}`);
    }
    await p.evaluate(() => document.querySelectorAll('tbody').forEach(b => b.remove()));  // typed data may say it
    const kata = await p.evaluate(() => [...document.querySelectorAll('.fio-halaman')].find(x => x.offsetParent)?.innerText.match(/\b(driver|pengemudi)\b/i)?.[0]);
    check(!kata, `${user} ${h}: still says ${kata}`);
  }
  await p.setViewportSize({width: 1280, height: 800});
  for (const h of pilih(LAPORAN)) {
    di = h;
    await p.goto(`${WEB}/desk/${h}`);
    const b = p.locator('.inner-group-button:visible', {hasText: 'Unduh'});
    check(await b.waitFor({timeout: 30000}).then(() => true, () => false), `${user} ${h}: no Unduh`);
    await p.locator('.datatable .dt-row:visible').nth(1).waitFor({timeout: 30000}).catch(() => check(false, `${user} ${h}: no rows`));
    await p.setViewportSize({width: 2400, height: 800});  // wider than the columns: they fill the card (fiori_spbe.bundle.js, penuhi)
    await p.waitForTimeout(1000);
    const kosong = await p.evaluate(() => {
      const w = [...document.querySelectorAll('.datatable')].find(x => x.offsetParent), s = w.querySelector('.dt-scrollable');
      return w.getBoundingClientRect().right - (s.offsetWidth - s.clientWidth) - w.querySelector('.dt-row-header').lastElementChild.getBoundingClientRect().right;
    });
    check(Math.abs(kosong) <= 2, `${user} ${h}: table leaves ${kosong} px blank`);
    await p.setViewportSize({width: 1280, height: 800});
    for (const [label, kepala] of [['Excel', 'PK\x03\x04'], ['PDF', '%PDF']]) {
      let d = null;
      for (let k = 0; k < 8 && !d; k++) {  // one PDF at a time per site, as above
        await b.locator('button').first().click();
        await p.screenshot({path: `${OUT}unduh_${user.split('@')[0]}_${h.replace(/\W+/g, '-')}.png`});
        const unduhan = p.waitForEvent('download', {timeout: 60000}).catch(() => null);
        const jawab = p.waitForResponse(/bpt\.unduh\.buat/, {timeout: 60000}).catch(() => null);
        await p.locator('.inner-group-button .dropdown-item:visible', {hasText: label}).click();
        const r = await jawab;
        if (r?.status() === 417 && /PDF lain/.test(await r.text())) { await p.waitForTimeout(1500); continue; }
        d = await unduhan;
        break;
      }
      if (!d) { check(false, `${user} ${h}: no ${label}`); continue; }
      const jalur = `${OUT}unduh_${user.split('@')[0]}_${h.replace(/\W+/g, '-')}.${label === 'PDF' ? 'pdf' : 'xlsx'}`;
      await d.saveAs(jalur);
      check(readFileSync(jalur).subarray(0, 4).toString('latin1') === kepala, `${user} ${h}: bad ${label}`);
    }
  }
  await ctx.close();
}
await Promise.all((process.env.UNDUH_USER?.split(',') || ['mor3@contoh.test', 'Administrator']).map(u => jalan(u).catch(e => check(false, `${u}: ${e.message.slice(0, 600)}`))));
await browser.close();
console.log(fails.length ? `unduh_desk: ${fails.length} gagal` : 'unduh_desk: lulus');
process.exit(fails.length ? 1 : 0);
