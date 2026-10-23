// Load test of the live demo (https://demo-bpt.smagri.id) as a person would use it, while the server records RAM.
// Read-only apart from two Asisten questions (a few Haiku calls). Passwords come from the droplet's akun-demo.txt at
// run time and are never printed. Run from anywhere: node tools/demo_tes.mjs
import {chromium} from 'playwright-core';
import {execFileSync} from 'node:child_process';

const SITE = 'https://demo-bpt.smagri.id', OUT = new URL('out/', import.meta.url).pathname;
const akun = Object.fromEntries(execFileSync('ssh', ['-o', 'BatchMode=yes', 'autoerpprod', 'cat ~/bpt/akun-demo.txt'])
  .toString().trim().split('\n').map(l => l.split('\t')));
const exe = process.env.HOME + '/Library/Caches/ms-playwright/chromium-1228/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing';
const browser = await chromium.launch({executablePath: exe, headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu']});
const hasil = [], gagal = [];
const catat = (ok, what) => { hasil.push((ok ? 'OK   ' : 'GAGAL ') + what); if (!ok) gagal.push(what); };

async function masuk(user) {
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}, acceptDownloads: true});
  const r = await ctx.request.post(`${SITE}/api/method/login`, {form: {usr: user, pwd: akun[user]}});
  catat(r.ok(), `login ${user} (${r.status()})`);
  return ctx;
}

async function buka(ctx, path, tunggu, label) {
  const page = await ctx.newPage(), errs = [];
  page.on('pageerror', e => errs.push(e.message));
  page.on('response', r => r.status() >= 400 && !/socket\.io/.test(r.url()) && errs.push(`${r.status()} ${r.url().slice(0, 100)}`));
  const t0 = Date.now();
  await page.goto(SITE + path, {waitUntil: 'domcontentloaded', timeout: 60000});
  await tunggu(page);
  const dt = (Date.now() - t0) / 1000;
  const dialog = await page.locator('.modal.show .modal-title').allTextContents().catch(() => []);
  catat(!errs.length && !dialog.length && dt < 15, `${label}: ${dt.toFixed(1)} s${errs.length ? ' | ' + errs.slice(0, 3).join(' ; ') : ''}${dialog.length ? ' | dialog ' + dialog : ''}`);
  return page;
}

const desk = p => p.waitForSelector('.page-container:visible .layout-main-section, .page-container:visible .frappe-list', {timeout: 45000});
const twin = p => p.waitForFunction(() => [...document.querySelectorAll('.bpt-live-host')]
  .some(h => h.shadowRoot?.querySelector('canvas')), null, {timeout: 60000}).then(() => p.waitForTimeout(8000));

try {
  // 1. Administrator: every heavy screen, three BPT Live tabs at once, a Surat Jalan PDF, Asisten
  const admin = await masuk('Administrator');
  const live = await buka(admin, '/desk/bpt-live', twin, 'Administrator BPT Live (peta)');
  catat(await live.evaluate(() => !!window.frappe?.realtime?.socket?.connected), 'live update (socket.io) tersambung');
  await live.screenshot({path: OUT + 'demo_bpt_live.jpg', type: 'jpeg', quality: 80});
  await Promise.all([1, 2, 3].map(i => buka(admin, '/desk/bpt-live', twin, `BPT Live tab paralel ${i}`)));
  for (const [path, label] of [['/desk/bpt', 'Workspace BPT'], ['/desk/retest-tabung', 'Daftar Retest Tabung'],
    ['/desk/tabung-lpg', 'Daftar Tabung LPG'], ['/desk/delivery-note', 'Daftar DO'], ['/desk/stock-entry', 'Daftar Stock Entry'],
    ['/desk/downtime-entry', 'Daftar Downtime'], ['/desk/workstation', 'Daftar Workstation']])
    await (await buka(admin, path, desk, label)).close();
  const rtb = (await (await admin.request.get(`${SITE}/api/resource/Retest Tabung?limit_page_length=1&order_by=creation desc`)).json()).data[0].name;
  await (await buka(admin, `/desk/retest-tabung/${rtb}`, p => p.waitForSelector('.form-layout', {timeout: 45000}), `Form ${rtb} + Jejak Proses`)).close();
  const dn = (await (await admin.request.get(`${SITE}/api/resource/Delivery Note?limit_page_length=1&filters=[["docstatus","=",1]]`)).json()).data[0].name;
  const t0 = Date.now();
  const pdf = await admin.request.get(`${SITE}/api/method/frappe.utils.print_format.download_pdf?doctype=Delivery%20Note&name=${encodeURIComponent(dn)}&format=Surat%20Jalan%20BPT`, {timeout: 120000});
  const body = await pdf.body();
  catat(pdf.ok() && body.subarray(0, 4).toString() === '%PDF', `PDF Surat Jalan ${dn}: ${((Date.now() - t0) / 1000).toFixed(1)} s, ${(body.length / 1024).toFixed(0)} KB`);

  const S = (page, js) => page.evaluate(`(() => { const r = document.getElementById('bpt-asisten')?.shadowRoot; ${js} })()`);
  const tanya = async (page, q) => {
    const n = await S(page, `return r.querySelectorAll('.msg.b').length`);
    await page.locator('#bpt-asisten').locator('#q').fill(q);
    await page.keyboard.press('Enter');
    await page.waitForFunction(n => document.getElementById('bpt-asisten').shadowRoot.querySelectorAll('.msg.b').length > n
      && !document.getElementById('bpt-asisten').shadowRoot.getElementById('kirim').disabled, n, {timeout: 150000});
    return [await S(page, `return [...r.querySelectorAll('.msg.b')].at(-1).innerText`),
      await S(page, `return [...r.querySelectorAll('.msg.err')].map(e => e.textContent).join()`)];
  };
  const ap = await buka(admin, '/desk/retest-tabung', desk, 'Asisten: halaman awal');
  await ap.waitForSelector('#bpt-asisten', {state: 'attached', timeout: 30000});
  await ap.locator('#bpt-asisten').locator('#fab').click();
  let t1 = Date.now(), [jawab, err] = await tanya(ap, 'Berapa retest di PT Sumedang Indah hari ini, dan berapa yang afkir?');
  catat(!err && jawab.length > 20, `Asisten jawab pertanyaan data: ${((Date.now() - t1) / 1000).toFixed(1)} s | ${(err || jawab).slice(0, 140).replace(/\s+/g, ' ')}`);
  t1 = Date.now(); [jawab, err] = await tanya(ap, 'Buatkan laporan jumlah retest per status hari ini sebagai grafik pai.');
  const tombol = await S(ap, `return [...[...r.querySelectorAll('.msg.b')].at(-1).querySelectorAll('.acts button')].map(b => b.textContent).join()`);
  catat(!err && /PDF/.test(tombol), `Asisten laporan: ${((Date.now() - t1) / 1000).toFixed(1)} s, tombol ${tombol}${err ? ' | ' + err : ''}`);
  await ap.screenshot({path: OUT + 'demo_asisten.jpg', type: 'jpeg', quality: 80});

  // 2. the three scoped demo logins
  for (const [user, path, tunggu] of [['pertamina@example.test', '/desk/bpt-live', twin], ['mor3@example.test', '/desk/bpt-live', twin],
    ['operator@example.test', '/desk/retest-tabung', desk]]) {
    const ctx = await masuk(user);
    const p = await buka(ctx, path, tunggu, `${user} ${path}`);
    await p.screenshot({path: OUT + `demo_${user.split('@')[0]}.jpg`, type: 'jpeg', quality: 80});
    await ctx.close();
  }
} catch (e) {
  catat(false, 'skrip berhenti: ' + e.message.split('\n')[0]);
} finally {
  await browser.close();
  console.log(hasil.join('\n'));
  console.log(gagal.length ? `\n${gagal.length} GAGAL` : '\nsemua OK');
}
