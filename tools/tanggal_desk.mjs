// The one date picker (bpt/public/js/tanggal.bundle.js) on every kind of screen that has a date: our own page, Dasbor's
// page fields, a report's filters, a dialog's Datetime and a form. Reads only. Pictures: OUT=<folder>.
// Run: node tools/tanggal_desk.mjs   (needs bench start and seed_demo; BPT_BENCH, BPT_PORT; PUTARAN=1|2|3 one pass: light, dark, phone)
import { chromium } from 'playwright-core';
import { execFileSync } from 'node:child_process';
import os from 'node:os';
const BENCH = process.env.BPT_BENCH || new URL('../../bpt-bench', import.meta.url).pathname, OUT = process.env.OUT;
const base = `http://bpt.localhost:${process.env.BPT_PORT || 8001}`;
const py = (code) => execFileSync(`${BENCH}/env/bin/python`, ['-c', `import frappe
frappe.init("bpt.localhost", sites_path="."); frappe.connect()
${code}`], { cwd: `${BENCH}/sites`, encoding: 'utf8' }).trim().split('\n').pop();
const masuk = () => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.local.login_manager.login_as("Administrator"); frappe.db.commit(); print(frappe.session.sid)`);
let sid; // two sign-ins of one account at once fail with error 1020: try again
for (let i = 1; !sid; i++) try { sid = masuk(); } catch (e) { if (i === 4) throw e; }
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); };
const browser = await chromium.launch({ executablePath: process.env.BPT_CHROME || undefined, headless: true });
// [name, route, the date field, what to click first]
const LAYAR = [
  ['laporan', 'laporan-spbe', '.ls-dari input'],
  ['dasbor', 'dasbor-proses', '.page-form [data-fieldname="from_date"] input'],
  ['rekap', 'query-report/Rekap Harian', '.page-form [data-fieldname="from_date"] input'],
  ['dokumen', 'dokumen-spa-lo', '.modal.show [data-fieldname="valid_to"] input', 'Buat SPA/LO'],
  ['spk', 'surat-perintah-kerja/new', '.form-page [data-fieldtype="Date"] input'],
];
const PUTARAN = [['light', { width: 1440, height: 900 }], ['dark', { width: 1440, height: 900 }], ['light', { width: 390, height: 844 }]];
for (const [tema, viewport] of PUTARAN.filter((_, i) => !process.env.PUTARAN || process.env.PUTARAN === String(i + 1))) {
  const ctx = await browser.newContext({ viewport, locale: 'id-ID' });
  await ctx.addCookies([{ name: 'sid', value: sid, url: base }]);
  const page = await ctx.newPage();
  for (const [nama, rute, kotak, tombol] of LAYAR) {
    const di = `${nama} ${tema} ${viewport.width}`;
    try {
      await page.goto(`${base}/desk/${rute}`, { waitUntil: 'domcontentloaded', timeout: 90000 });
      await page.waitForFunction(() => window.bpt?.tanggal, null, { timeout: 90000 });
      await page.evaluate((t) => document.documentElement.setAttribute('data-theme', t), tema);
      if (tombol) await page.getByRole('button', { name: tombol }).first().click({ timeout: 30000 });
      const el = page.locator(kotak).first();
      await el.waitFor({ timeout: 45000 });
      if (nama === 'spk') await page.keyboard.press('Escape'); // the first field's own list covers the date
      else await page.waitForFunction((k) => document.querySelector(k)?.value, kotak, { timeout: 45000 });
      if (tombol) await page.waitForTimeout(1000); // the dialog moves the focus to its first field once it is open
      const semula = await el.inputValue();
      await el.click();
      const kal = page.locator('.datepicker.active');
      await kal.waitFor({ timeout: 5000 });
      await page.waitForTimeout(300); // its slide-in
      const d = await kal.evaluate((k) => { const r = k.getBoundingClientRect(); return { hari: k.querySelector('.datepicker--day-name').textContent, x: r.x, kanan: r.right, y: r.y, bawah: r.bottom, w: innerWidth, h: innerHeight, judul: k.querySelector('.datepicker--nav-title').textContent }; });
      check(d.hari === 'Sen', `${di}: week starts on ${d.hari}`);
      check(/Januari|Februari|Maret|April|Mei|Juni|Juli|Agustus|September|Oktober|November|Desember/.test(d.judul), `${di}: title ${d.judul}`);
      check(d.x >= 0 && d.kanan <= d.w + 1 && d.y >= 0 && d.bawah <= d.h + 1, `${di}: calendar cut ${JSON.stringify(d)}`);
      const jarak = await el.evaluate((i) => { const s = getComputedStyle(i); return [s.paddingLeft, s.backgroundPositionX, s.backgroundImage !== 'none']; });
      check(jarak[2] && jarak[1].includes(jarak[0]), `${di}: insets ${jarak}`);
      check(await el.inputValue() === semula, `${di}: opening the calendar changed ${semula} to ${await el.inputValue()}`);
      if (semula) check(await kal.locator('.datepicker--cell-day.-selected-').count() === 1, `${di}: the chosen day is not marked`);
      if (semula) { const w = await kal.locator('.-selected-').first().evaluate((c) => { const s = getComputedStyle(c); return [s.color, s.backgroundColor].map((x) => x.match(/\d+/g).slice(0, 3).reduce((n, v) => n + +v, 0)); }); check(Math.abs(w[0] - w[1]) > 250, `${di}: the chosen day cannot be read (${w})`); }
      if (nama === 'laporan') check(await page.evaluate(() => Math.abs(document.querySelector('.ls-dari input').getBoundingClientRect().bottom - document.querySelector('.ls-spbe').getBoundingClientRect().bottom) < 2 || innerWidth < 768), `${di}: the filter row is not level`);
      if (OUT) await page.screenshot({ path: `${OUT}/${nama}-${tema}-${viewport.width}.png` });
      // keys: down lights a day, Escape closes only the calendar
      await page.keyboard.press('ArrowDown');
      check(await kal.locator('.datepicker--cell.-focus-').count() === 1, `${di}: ArrowDown lights no day`);
      await page.keyboard.press('Escape');
      check(await page.locator('.datepicker.active').count() === 0, `${di}: Escape leaves the calendar open`);
      if (tombol) check(await page.locator('.modal.show').count() === 1, `${di}: Escape closed the dialog`);
      check(await el.inputValue() === semula, `${di}: the value changed`);
      if (nama === 'dokumen') { // a click on the chosen day keeps it; a typed date wins over the day the keys lit
        await el.click(); await kal.locator('.datepicker--cell-day.-selected-').click(); await page.waitForTimeout(200);
        check(await el.inputValue() === semula, `${di}: a click on the chosen day left "${await el.inputValue()}"`);
        await page.keyboard.press('Escape'); await el.click(); await page.keyboard.press('ArrowDown');
        await el.fill('31-12-2026 10:00:00'); await page.keyboard.press('Enter'); await page.waitForTimeout(400);
        check((await el.inputValue()).startsWith('31-12-2026'), `${di}: Enter turned the typed date into ${await el.inputValue()}`);
        await page.keyboard.press('Escape');
        check(await page.locator('.modal.show').count() === 1, `${di}: the dialog closed`);
      }
      if (nama === 'laporan') { // a picked day reloads the report
        await el.click();
        const [jawab] = await Promise.all([page.waitForResponse((r) => r.url().includes('spbe_laporan.data')), kal.locator('.datepicker--cell-day:not(.-selected-):not(.-other-month-)').first().click()]);
        check(/dari=\d{4}-\d\d-01/.test(jawab.url()), `${di}: asked ${jawab.url()}`);
      }
      if (tombol) { await page.keyboard.press('Escape'); await page.waitForTimeout(500); }
    } catch (e) { fails.push(`${di}: ${String(e).split('\n')[0]}`); if (OUT) await page.screenshot({ path: `${OUT}/gagal-${nama}-${tema}-${viewport.width}.png` }); }
  }
  await ctx.close();
}
await browser.close();
py(`frappe.db.sql("delete from tabSessions where sid=%s", ${JSON.stringify(sid)}); frappe.db.commit(); print("ok")`);
console.log(fails.length ? fails.join('\n') : 'tanggal OK'); process.exit(fails.length ? 1 : 0);
