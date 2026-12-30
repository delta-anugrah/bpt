// Every button with a label carries an icon (ikon_tombol.bundle.js, Abel 2026-12-25), in real Desk as Administrator (or
// IKON_USER) on a mode tunggal site with seed_demo's users: the SPBE and BPT screens, their dialogs, lists, a form, a report
// and the Developer pages, at 1440 and 390 px. Lists each labelled button without an icon, an icon drawn twice and a
// label cut inside its button. Last line `ikon_desk: lulus`. Usage: WEB=http://bpt.localhost:8001 node tools/ikon_desk.mjs.
// Stills to out/ikon_*.png.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'bpt.localhost', WEB = process.env.WEB || `http://${SITE}:8001`, USER = process.env.IKON_USER || 'Administrator';
const sid = execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe
frappe.init(site=${JSON.stringify(SITE)}, sites_path=".")
frappe.connect()
from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True
frappe.local.login_manager.login_as(${JSON.stringify(USER)}); frappe.db.commit(); print(frappe.session.sid)`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
mkdirSync(OUT, {recursive: true});
const HALAMAN = process.env.IKON_HALAMAN?.split(',') || ['dokumen-spa-lo', 'master-spbe?tab=kendaraan', 'data-kendaraan', 'kejadian-gate', 'wajah-gagal', 'laporan-spbe', 'cctv-gate', 'dasbor-proses', 'spbe-live',
  'retest-tabung', 'kendaraan-spbe', 'alokasi-tabung/view/report', 'surat-perintah-kerja', 'delivery-note/new', 'user/new', 'query-report/Rekap Harian',
  'setelan-akses', 'kunci-api', 'uji-model', 'pantau-spbe', 'setelan-kamera', 'retest-demo'];
const DIALOG = {'dokumen-spa-lo': ['.impor', '.buat', '.simulasi'], 'master-spbe?tab=kendaraan': ['.tambah', '.tambah-data']};
const fails = [];
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined});
// visible labelled buttons, shadow roots included; Frappe's own icon-only, tab and link buttons are not labels
const lihat = (p) => p.evaluate(() => {
  const akar = [document, ...[...document.querySelectorAll('*')].map(e => e.shadowRoot).filter(Boolean)], salah = [];
  let n = 0;
  for (const a of akar) for (const b of a.querySelectorAll('button.btn, button.fio-tombol, button.tombol, .sim button')) {
    const teks = b.innerText.trim(), r = b.getBoundingClientRect();
    if (!teks || !r.width || !b.checkVisibility() || b.matches('[role=tab], [role=switch], .btn-link, .dropdown-item, .btn-paging, .saklar button') || /^Navigate to/.test(teks)) continue;
    n++;
    const ikon = b.querySelectorAll('.bpt-ikon').length;
    if (!b.querySelector('svg, img, i, .icon')) salah.push('no icon: ' + teks);
    if (b.querySelector('.bpt-ikon')?.textContent) salah.push('icon adds text: ' + teks);
    if (ikon > 1) salah.push('icon twice: ' + teks);
    if (b.scrollWidth > b.clientWidth + 2) salah.push('label cut: ' + teks);
  }
  const t0 = performance.now(); bpt.ikon.pasang(); const ms = performance.now() - t0;
  if (ms > 50) salah.push(`slow pass: ${Math.round(ms)} ms`);
  return {n, salah: [...new Set(salah)]};
});
try {
  { // the session's first page alone: two at once each made their own CSRF token
    const ctx = await browser.newContext(), p = await ctx.newPage();
    await ctx.addCookies([{name: 'sid', value: sid, url: WEB}]);
    await p.goto(`${WEB}/desk`, {timeout: 60000});
    await ctx.close();
  }
  await Promise.all([1440, 390].map(async (lebar) => {
    const ctx = await browser.newContext({viewport: {width: lebar, height: 900}});
    await ctx.addCookies([{name: 'sid', value: sid, url: WEB}]);
    const p = await ctx.newPage();
    p.setDefaultNavigationTimeout(60000);
    p.on('pageerror', e => /removeChild/.test(e.message) || fails.push(`${lebar}: js ${e.message}`));
    const cek = async (nama) => {
      const {n, salah} = await lihat(p);
      console.log(`${nama} @${lebar}: ${n} buttons${salah.length ? ' | ' + salah.join(' | ') : ''}`);
      fails.push(...salah.map(s => `${nama} @${lebar}: ${s}`));
      await p.screenshot({path: `${OUT}ikon_${nama.replace(/\W+/g, '_')}_${lebar}.png`}).catch(() => {});
    };
    for (const h of HALAMAN) {
      await p.goto(`${WEB}/desk/${h}`);
      await p.waitForTimeout(4000);
      await cek(h);
      for (const d of DIALOG[h] || []) {
        await p.locator(d + ':visible').first().click({timeout: 8000}).catch(() => fails.push(`${h} @${lebar}: ${d} did not open`));
        await p.waitForTimeout(1200);
        await cek(h + ' ' + d);
        await p.goto('about:blank'); await p.goto(`${WEB}/desk/${h}`); await p.waitForTimeout(3000);
      }
    }
  }));
} finally {
  await browser.close();
}
console.log(fails.length ? `ikon_desk: GAGAL (${fails.length})` : 'ikon_desk: lulus');
process.exitCode = fails.length ? 1 : 0;
