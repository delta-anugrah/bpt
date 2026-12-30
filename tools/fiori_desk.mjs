// The SPBE, BPT and Developer screens in their Fiori look (Abel 2026-12-19), at four widths, in real Desk on
// bpt.localhost:8001 (env CRAWL_SITE names another tunggal site, BPT_PORT another port). Needs `bench start` and seed_demo's users. For every screen and width it saves
// a still to tools/out/fiori/<screen>-<width>.png and fails on: no `body.bpt-fiori`, a page wider than the window (a
// sideways scroll outside a `.fio-gulir` table box), two visible text boxes that overlap, a text cut off by its own
// box, a control spilling out of its card, a Frappe dialog, a JS error or an HTTP 5xx. Also checks Desk home keeps
// the old look. Env LAYAR=<name,...> runs only those screens, LEBAR=<w,...> only those widths; the cloud-only
// screens run only when named: `LAYAR=bengkel,bengkel-rilis,pengguna-bengkel CRAWL_SITE=<sumber site>`. Last line `fiori_desk: lulus`.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench';
const OUT = new URL('out/fiori/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'bpt.localhost';
const py = (code) => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(SITE)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = (user) => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);

// [name, user, path, fiori expected]
const SEMUA = [
  ['master-perusahaan', 'mor3@contoh.test', 'master-spbe', true],
  ['master-kendaraan', 'mor3@contoh.test', 'master-spbe?tab=kendaraan', true],
  ['master-awak', 'mor3@contoh.test', 'master-spbe?tab=awak', true],
  ['dokumen', 'mor3@contoh.test', 'dokumen-spa-lo', true],
  ['dokumen-pertamina', 'pertamina@contoh.test', 'dokumen-spa-lo', true],
  ['kendaraan', 'mor3@contoh.test', 'data-kendaraan', true],
  ['kejadian', 'mor3@contoh.test', 'kejadian-gate', true],
  ['wajah', 'Administrator', 'wajah-gagal', true],
  ['laporan', 'mor3@contoh.test', 'laporan-spbe', true],
  ['spbe-live', 'pertamina@contoh.test', 'spbe-live', true],
  ['plant-floor', 'Administrator', 'plant-floor?sidebar=SPBE', true],
  ['workstation', 'Administrator', 'workstation?sidebar=SPBE', true],
  ['downtime', 'Administrator', 'downtime-entry?sidebar=SPBE', true],
  // BPT's screens too since 2026-12-20; Desk home and BPT Live keep their own look
  ['bpt-live', 'pertamina@contoh.test', 'bpt-live', false],
  ['bpt-dasbor', 'mor3@contoh.test', 'dasbor-proses', true],
  ['rekap-harian', 'mor3@contoh.test', 'query-report/Rekap Harian', true],
  ['status-stasiun', 'operator@sumedang.test', 'query-report/Status Stasiun', true],
  ['retest-tabung', 'mor3@contoh.test', 'retest-tabung?sidebar=Laporan', true],
  ['retest-form', 'Administrator', 'retest-tabung/RTB-0399231?sidebar=BPT', true],
  ['alokasi', 'pertamina@contoh.test', 'alokasi-tabung/view/report?sidebar=Alokasi', true],
  ['spk', 'pertamina@contoh.test', 'surat-perintah-kerja?sidebar=Alokasi', true],
  ['bpt-stasiun', 'Administrator', 'workstation?sidebar=BPT', true],
  ['stock-entry', 'Administrator', 'stock-entry?sidebar=BPT', true],
  ['do', 'Administrator', 'delivery-note?sidebar=BPT', true],
  ['home', 'pertamina@contoh.test', '', false],
  // the Developer menu since 2026-12-25
  ['dev-setelan-kamera', 'Administrator', 'setelan-kamera', true],
  ['dev-baca-kamera', 'Administrator', 'baca-kamera', true],
  ['dev-uji-model', 'Administrator', 'uji-model', true],
  ['dev-pantau', 'Administrator', 'pantau-spbe', true],
  ['dev-retest-demo', 'Administrator', 'retest-demo', true],
  ['dev-setelan-akses', 'Administrator', 'setelan-akses', true],
  ['dev-kunci-api', 'Administrator', 'kunci-api', true],
  // cloud only: Lokasi and an owner's operators
  ['bengkel', 'Administrator', 'bengkel', true],
  ['bengkel-rilis', 'Administrator', 'bengkel?tab=rilis', true],
  ['pengguna-bengkel', 'pemilik@sumedang.test', 'pengguna-bengkel', true],
];
const pilih = (process.env.LAYAR || '').split(',').filter(Boolean);
const LAYAR = pilih.length ? SEMUA.filter(([n]) => pilih.includes(n)) : SEMUA.filter(([n]) => !/bengkel/.test(n));
const LEBAR = (process.env.LEBAR || '1440,1024,768,390').split(',').map(Number);

// Runs in the page: every layout fault it can see in the main section (the sidebar is Frappe's own).
const PERIKSA = () => {
  const salah = [], root = document.querySelector('.main-section') || document.body, vw = innerWidth;
  const r = (e) => e.getBoundingClientRect();
  // the part of a box a person can see: cut by every ancestor that clips its overflow (a list's own scroll box hides
  // the rows below its edge, an ellipsis cell the end of its text)
  const zicht = (e) => {
    let {left, top, right, bottom} = r(e);
    for (let p = e.parentElement; p && p !== document.body; p = p.parentElement) {
      if (getComputedStyle(p).overflow === 'visible') continue;
      const q = r(p);
      left = Math.max(left, q.left); top = Math.max(top, q.top); right = Math.min(right, q.right); bottom = Math.min(bottom, q.bottom);
    }
    return {left, top, right, bottom};
  };
  // visible to a person: screen-reader-only text (clipped to 1px) does not count
  const tampak = (e) => { const s = getComputedStyle(e); const b = r(e); return s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0 && b.width > 2 && b.height > 2
    && s.clip !== 'rect(0px, 0px, 0px, 0px)' && !/inset\(50%\)|inset\(100%\)/.test(s.clipPath) && !e.closest('.sr-only, .visually-hidden, [aria-hidden="true"]'); };
  const nama = (e) => (e.tagName.toLowerCase() + (e.className && typeof e.className === 'string' ? '.' + e.className.trim().split(/\s+/).slice(0, 2).join('.') : '') + ' "' + (e.innerText || e.value || '').trim().slice(0, 30) + '"');
  // sideways scroll of the whole page
  const lebar = document.scrollingElement.scrollWidth;
  if (lebar > vw + 1) {
    const pelaku = [...root.querySelectorAll('*')].filter((e) => tampak(e) && r(e).right > vw + 1 && !e.closest('.fio-gulir, .dt-scrollable, .frappe-list .result, .grid-body')).slice(0, 3).map(nama);
    salah.push(`halaman melebar ${lebar}px > ${vw}px: ${pelaku.join(' | ')}`);
  }
  // leaves that carry text, buttons, fields, badges
  const daun = [...root.querySelectorAll('button, a, label, input, select, textarea, th, td, h1, h2, h3, h4, h5, h6, p, span, li, .fio-status, .indicator-pill, .btn')]
    .filter((e) => tampak(e) && !e.closest('.modal, .dropdown-menu, canvas, svg, .bpt-asisten, [class*="asisten"]'))
    .filter((e) => (e.matches('input, select, textarea, button, .btn') || [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())));
  // clipped text: a box narrower than its text, without an ellipsis
  for (const e of daun) {
    const s = getComputedStyle(e);
    if (e.matches('input, select, textarea, td, th')) continue;
    if (e.scrollWidth > e.clientWidth + 2 && s.overflowX !== 'visible' && s.textOverflow !== 'ellipsis' && !e.closest('.fio-gulir, .dt-scrollable')) salah.push('teks terpotong: ' + nama(e));
  }
  // overlaps between unrelated boxes
  const kotak = daun.slice(0, 500).map((e) => [e, zicht(e)]);
  for (let i = 0; i < kotak.length; i++) for (let j = i + 1; j < kotak.length; j++) {
    const [a, ra] = kotak[i], [b, rb] = kotak[j];
    if (a.contains(b) || b.contains(a)) continue;
    // Frappe draws an empty Select's placeholder over the select itself, by design
    const ctl = a.closest('.frappe-control');
    if (ctl && ctl === b.closest('.frappe-control') && (a.closest('.placeholder') || b.closest('.placeholder'))) continue;
    const x = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left), y = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top);
    if (x > 3 && y > 3) {
      // two cells of one scrolled table never overlap; a sticky header over a scrolled row is fine
      if (a.closest('.fio-gulir') && a.closest('.fio-gulir') === b.closest('.fio-gulir') && (getComputedStyle(a).position === 'sticky' || getComputedStyle(b).position === 'sticky')) continue;
      // the same in Frappe's list: cells scrolled sideways pass under its opaque sticky right column (time, comments)
      const kanan = (e) => e.closest('.result-container .level-right');
      if (a.closest('.result-container') && a.closest('.result-container') === b.closest('.result-container') && (kanan(a) && !kanan(a).contains(b) || kanan(b) && !kanan(b).contains(a))) continue;
      // Setelan Akses' save bar is opaque and stays at the bottom while the switches scroll under it
      const bilah = (e) => e.closest('.bpt-akses .tombol');
      if (bilah(a) !== bilah(b)) continue;
      salah.push(`tumpang tindih: ${nama(a)} x ${nama(b)}`);
    }
  }
  // a control spilling out of its card / header / filter bar
  for (const kartu of root.querySelectorAll('.fio-kartu, .fio-kepala, .fio-filter, .fio-ubin, .fio-toolbar')) {
    if (!tampak(kartu)) continue;
    const rk = r(kartu);
    for (const e of kartu.querySelectorAll('button, input, select, .fio-tombol, .fio-status, label')) {
      if (!tampak(e) || e.closest('.fio-gulir, .bpt-akses .daftar-peran')) continue; // the role strip scrolls sideways on a phone
      const re = r(e);
      if (re.right > rk.right + 1 || re.left < rk.left - 1) salah.push('keluar kartu: ' + nama(e));
    }
  }
  return {fiori: document.body.classList.contains('bpt-fiori'), salah: [...new Set(salah)].slice(0, 25)};
};

mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true,
  args: process.env.BPT_HOST_IP ? ['--host-resolver-rules=MAP *.localhost ' + process.env.BPT_HOST_IP] : []});
const gagal = [], sid = {};
for (const [nama, user, path, fiori] of LAYAR) {
  sid[user] ||= login(user);
  for (const w of LEBAR) {
    const ctx = await browser.newContext({viewport: {width: w, height: w < 500 ? 844 : 900}, deviceScaleFactor: 1});
    await ctx.addCookies([{name: 'sid', value: sid[user], domain: SITE, path: '/'}]);
    const page = await ctx.newPage(), errs = [];
    page.on('pageerror', (e) => errs.push('js: ' + e.message));
    // Frappe catches errors in its own callbacks and only logs them: a sidebar patch that threw left the page blank
    page.on('console', (m) => m.type() === 'error' && /(Type|Reference|Syntax)Error/.test(m.text()) && errs.push('console: ' + m.text().split('\n')[0]));
    page.on('response', (x) => x.status() >= 500 && errs.push(`http ${x.status()} ${x.url()}`));
    await page.addInitScript(() => { window.__dialog = []; document.addEventListener('DOMContentLoaded', () => {
      const t = setInterval(() => { if (!window.frappe?.msgprint) return; clearInterval(t);
        for (const n of ['msgprint', 'throw']) { const o = frappe[n]; frappe[n] = function (...a) { window.__dialog.push(String(a[0]?.message || a[0] || '')); return o.apply(this, a); }; } }, 50); }); });
    try {
      await page.goto(`http://${SITE}:${process.env.BPT_PORT || 8001}/desk/${path}`, {waitUntil: 'domcontentloaded'});
      await page.waitForTimeout(Number(process.env.TUNGGU_MS) || 3500);
      const hasil = await page.evaluate(PERIKSA);
      const dialog = await page.evaluate(() => window.__dialog || []);
      await page.screenshot({path: `${OUT}${nama}-${w}.png`, fullPage: true});
      const tanda = `${nama} @${w}`;
      if (hasil.fiori !== fiori) gagal.push(`${tanda}: body.bpt-fiori ${hasil.fiori ? 'ada' : 'tidak ada'}`);
      for (const s of hasil.salah) gagal.push(`${tanda}: ${s}`);
      for (const d of dialog) gagal.push(`${tanda}: dialog "${d.slice(0, 80)}"`);
      // at 1440: Master SPBE's sidebar marks its own tab only (Frappe alone marked the last link, Awak), and a dialog
      // field without its own placeholder gets one (fiori_spbe.bundle.js)
      const TAB = {'master-perusahaan': 'Transportir & Agen', 'master-kendaraan': 'Kendaraan', 'master-awak': 'AMT'};
      if (w === 1440 && TAB[nama]) {
        const aktif = await page.$$eval('.body-sidebar .active-sidebar .sidebar-item-label', (l) => l.map((e) => e.textContent.trim()));
        if (aktif.join('|') !== TAB[nama]) gagal.push(`${tanda}: sidebar aktif ${JSON.stringify(aktif)}, harus "${TAB[nama]}"`);
        // the suggested company code (master_spbe.bundle.js)
        const kd = await page.evaluate(() => [
          bpt.master.kode_dari('PT Mitra Tangki Nusantara', 'TRANSPORTER'), bpt.master.kode_dari('PT Pasundan Trans', 'TRANSPORTER'),
          bpt.master.kode_dari('TES ADS', 'AGENT'), bpt.master.kode_dari('PT Pertamina', 'AGENT', new Set(['AGN-PRT'])),
          bpt.master.kode_dari('  PT  ', 'AGENT')]);
        if (JSON.stringify(kd) !== JSON.stringify(['TRP-MTN', 'TRP-PTR', 'AGN-TAD', 'AGN-PRT-2', '']))
          gagal.push(`${tanda}: kode_dari ${JSON.stringify(kd)}`);
      }
      if (w === 1440 && nama === 'dokumen') {
        // a filter opens the list with its search box; picking by search sets the value and turns the filter blue
        const warna = () => page.$eval('.f-status', (s) => getComputedStyle(s).backgroundColor);
        const polos = await warna();
        await page.click('.f-status');
        await page.waitForSelector('.fio-pilihan .fio-pilihan-cari:focus', {state: 'attached'});
        // a short list has its search box too (Status has 5 options)
        if (!(await page.isVisible('.fio-pilihan .fio-pilihan-cari'))) gagal.push(`${tanda}: kotak cari tidak tampil di daftar pendek`);
        await page.keyboard.type('belum dipakai');
        await page.keyboard.press('Enter');
        const st = await page.$eval('.f-status', (s) => [s.value, !!document.querySelector('.fio-pilihan')]);
        if (st[0] !== 'OPEN' || st[1]) gagal.push(`${tanda}: dropdown filter ${JSON.stringify(st)}`);
        if ((await warna()) === polos) gagal.push(`${tanda}: filter aktif tidak berwarna`);
        await page.screenshot({path: `${OUT}${nama}-filter-${w}.png`, clip: {x: 0, y: 0, width: w, height: 320}});
        await page.click('.bpt-dokumen .fio-toolbar .buat');
        await page.waitForSelector('.modal.show [data-fieldname="number"] input');
        // the dialog sits in the middle of the window
        const tengah = await page.$eval('.modal.show .modal-content', (m) => {
          const r = m.getBoundingClientRect();
          return Math.abs(r.top - (innerHeight - r.bottom)) < 40 || r.height > innerHeight - 80;
        });
        if (!tengah) gagal.push(`${tanda}: dialog tidak di tengah`);
        const ph = await page.evaluate(() => [
          document.querySelector('.modal.show [data-fieldname="spbe"] .placeholder')?.textContent.trim(),
          document.querySelector('.modal.show [data-fieldname="number"] input')?.placeholder]);
        if (ph[0] !== 'Pilih SPBE' || ph[1] !== 'Ketik nomor dokumen') gagal.push(`${tanda}: placeholder dialog ${JSON.stringify(ph)}`);
        // in a dialog the list opens inside it; Escape closes the list only. Wait out the dialog's fade first: Frappe
        // focuses its first field when shown, which closed a list opened sooner (no person clicks that fast)
        await page.waitForTimeout(800);
        await page.click('.modal.show [data-fieldname="type"] select');
        await page.waitForSelector('.modal.show .fio-pilihan .fio-pilihan-cari:focus', {state: 'attached'});
        await page.screenshot({path: `${OUT}${nama}-dropdown-${w}.png`});
        await page.keyboard.press('Escape');
        const sisa = await page.evaluate(() => [!!document.querySelector('.fio-pilihan'), !!document.querySelector('.modal.show')]);
        if (sisa[0] || !sisa[1]) gagal.push(`${tanda}: Escape di dropdown dialog ${JSON.stringify(sisa)}`);
        await page.keyboard.press('Escape');
      }
      for (const e of errs) gagal.push(`${tanda}: ${e.slice(0, 160)}`);
      console.log(`${tanda}: ${hasil.salah.length + dialog.length + errs.length ? 'ADA MASALAH' : 'ok'}`);
    } catch (e) {
      gagal.push(`${nama} @${w}: ${e.message.split('\n')[0]}`);
    }
    await ctx.close();
  }
}
await browser.close();
py(`for s in ${JSON.stringify(Object.values(sid))}:\n    frappe.db.delete("Sessions", {"sid": s})\nfrappe.db.commit()`);
if (gagal.length) {
  console.log(gagal.join('\n'));
  console.log(`fiori_desk: GAGAL (${gagal.length})`);
  process.exit(1);
}
console.log('fiori_desk: lulus');
