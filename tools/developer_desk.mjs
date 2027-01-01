// The Developer menu in real Desk (Abel 2026-11-19), on a site of any mode: tunggal (seed_demo's users), sumber
// (cloud.localhost) or salinan (onprem.localhost). Env CRAWL_SITE (default bpt.localhost) and BPT_PORT (default 8001:
// `bench start`'s web) name it. Each user signs in like `bench browse` (a session deleted at the end, no OTP: the
// bench flag), as kendaraan_desk.mjs does.
//   Administrator: the Developer icon and its sidebar for the site's mode (`HARAP`: tunggal Kamera, Demo, Perusahaan
//     (Paket); sumber Kamera, Bengkel page, Perangkat; salinan Replikasi; Akun and Sistem in every mode, Abel
//     2026-12-26); no Company in the BPT sidebar, no System or Users sidebar or tile, no Bengkel in Pengguna; /desk/setelan-kamera shows the status box and its buttons (Simulasi salah baca in tunggal only, never clicked)
//     (salinan: a "not in this mode" line, no button, no dialog); Tes kirim ke grup answers an alert, clicked
//     only where Telegram is not set up; a value saved on the form is what the feature reads (the site's own value put
//     back); every Developer link opens with no dialog; the tile opens the first link.
//   A user without System Manager (the SMD owner, a cloud owner, a copy's Pertamina user): no Developer icon or
//     sidebar; bpt.baca_manual.status answers 403.
// Fails on any dialog, JS error or HTTP 4xx/5xx (but the owner's refused call). Stills to out/developer_*.jpg. Last
// line `developer_desk: lulus`.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'bpt.localhost', PORT = process.env.BPT_PORT || '8001';
// BPT_DOCKER=1: the local Docker stack (make up, bpt-docker.localhost:8090); its backend container runs the Python
const [PY, PRE] = process.env.BPT_DOCKER
  ? ['docker', ['compose', '-p', 'bpt-local', 'exec', '-T', '-w', '/home/frappe/frappe-bench/sites', 'backend', '/home/frappe/frappe-bench/env/bin/python']]
  : [BENCH + '/env/bin/python', []];
const py = code => execFileSync(PY, [...PRE, '-c', `import frappe\nfrappe.init(site=${JSON.stringify(SITE)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: process.env.BPT_DOCKER ? undefined : BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = user => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True  # the bench's own session: no OTP on the cloud or the copy (replikasi/akun.py)
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true, args: ['--use-angle=metal']});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); }, sids = [];
const JAGA = `(() => { if (window.__dialog) return; window.__dialog = [];
  for (const n of ['msgprint', 'throw']) { const o = frappe[n]; frappe[n] = function (...a) {
    const t = String(a[0]?.message || a[0] || '');
    if (!a[0]?.alert && !/"alert":\s*1/.test(t)) window.__dialog.push(t);  // alert: 1 is the save toast, not a dialog
    return o.apply(this, a); }; } })()`;
const base = `http://${SITE}:${PORT}`;

async function open(user, path, {izin4xx = false} = {}) {
  const sid = login(user);
  sids.push(sid);
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}});
  const page = await ctx.newPage();
  page.setDefaultNavigationTimeout(Number(process.env.DEVELOPER_NAV_MS) || 60000);
  page.errs = [];
  page.on('pageerror', e => page.errs.push('js: ' + e.message));
  page.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource|Unauthorized|403|404/.test(m.text()) && page.errs.push('console: ' + m.text()));
  page.on('response', r => r.status() >= 400 && !(izin4xx && r.status() < 500) && !/socket\.io|\/icons\/desktop_icons\//.test(r.url()) && page.errs.push(`http ${r.status()} ${r.url()}`));
  await page.goto(`${base}/app?sid=${sid}`);
  await pergi(page, path);
  return page;
}
async function pergi(page, path) {
  await page.goto(base + path);
  await page.waitForFunction(() => window.frappe?.csrf_token && window.frappe?.boot, null, {timeout: 60000});
  await page.evaluate(JAGA);
  await page.waitForTimeout(1500);
}
const dialog = async (page, siapa) => {
  const d = await page.evaluate(() => window.__dialog.splice(0));
  check(!d.length, `${siapa}: a dialog: ${d.join(' | ').slice(0, 200)}`);
  check(!page.errs.length, `${siapa}: ${page.errs.splice(0).join(' | ').slice(0, 400)}`);
};
const SB = (page, key) => page.evaluate(k => {
  const sb = (frappe.boot.workspace_sidebar_item || {})[k];
  return sb ? (sb.items || []).map(i => i.link_to || i.label) : null;
}, key);

// what each mode keeps (blokir.DEVELOPER_MODE), the pages to open, the tile's first link, a non-System-Manager to try
const MODE = py('from bpt.replikasi import mode\nprint(mode())');
const AKUN = ['Akun', 'User', 'setelan-akses', 'Activity Log'];
const SISTEM = ['System Health Report', 'Error Log', 'RQ Job', 'Scheduled Job Type'];
const BUKA = ['/desk/user', '/desk/activity-log', '/desk/system-health-report', '/desk/error-log', '/desk/rq-job', '/desk/scheduled-job-type'];
const HARAP = {
  tunggal: {sb: [...AKUN, 'Lokasi & PC', 'Company', 'pantau-spbe', 'Kamera', 'Setelan Kamera', 'Baca Kamera', 'uji-model', 'Demo', 'Retest Demo', 'SPBE Demo', 'Sistem', 'kunci-api', ...SISTEM],
    buka: ['/desk/baca-kamera', '/desk/retest-demo', '/desk/spbe-demo', '/desk/company', '/desk/setelan-akses', '/desk/kunci-api', ...BUKA],
    tile: /\/user(\/|$|\?)/, lain: 'pemilik@sumedang.test'},
  sumber: {sb: [...AKUN, 'Lokasi & PC', 'bengkel', 'Perangkat Lokasi', 'Company', 'pantau-spbe', 'Kamera', 'Setelan Kamera', 'Baca Kamera', 'uji-model', 'Sistem', 'kunci-api', ...SISTEM],
    buka: ['/desk/baca-kamera', '/desk/bengkel', '/desk/perangkat-lokasi', '/desk/company', '/desk/setelan-akses', '/desk/kunci-api', ...BUKA], tile: /\/user(\/|$|\?)/,
    lain: py('print((frappe.get_all("Has Role", {"role": "Pemilik BPT", "parenttype": "User"}, pluck="parent", limit=1) or [""])[0])')},
  salinan: {sb: ['Akun', 'User', 'Activity Log', 'Replikasi', 'Status Replikasi', 'Arsip Replikasi', 'Sistem', ...SISTEM],
    buka: ['/desk/status-replikasi', '/desk/arsip-replikasi', ...BUKA],
    // a Pertamina user without a temporary password (an expired one is refused at sign-in, rightly)
    tile: /\/user(\/|$|\?)/, lain: py(`print(next((u for u in frappe.get_all("Has Role", {"role": "Pertamina", "parenttype": "User"},
  pluck="parent") if not frappe.db.get_value("User", u, "bpt_sandi_sementara")), ""))`)},
}[MODE];
if (!HARAP) { console.log('developer_desk: unknown mode ' + MODE); process.exit(1); }
const FITUR = MODE !== 'salinan';  // the camera feature runs in tunggal and sumber only
console.log(`${SITE}: mode ${MODE}`);

try {
  // Administrator
  let page = await open('Administrator', '/desk/setelan-kamera');
  check(await page.evaluate(() => (frappe.boot.desktop_icons || []).some(i => i.label === 'Developer')), 'Administrator: no Developer icon');
  // a Single's own menu item is marked active (brand.bundle.js; Frappe marks none, 2026-12-25); not in the copy's menu
  if (FITUR) await page.waitForFunction(() => document.querySelector('.active-sidebar')?.innerText.trim() === 'Setelan Kamera', null, {timeout: 15000})
    .catch(() => fails.push('Setelan Kamera is not the active sidebar item'));
  const dev = await SB(page, 'developer');
  check(JSON.stringify(dev) === JSON.stringify(HARAP.sb), `Developer sidebar in ${MODE}: ` + JSON.stringify(dev));
  check(!(await SB(page, 'bpt') || []).includes('Company'), 'the BPT sidebar still has Perusahaan (Paket)');
  // Frappe's own two admin menus are gone: their useful screens are in Developer (Abel 2026-12-26)
  for (const s of ['system', 'users']) check(await SB(page, s) === null, `the ${s} sidebar is still there`);
  check(!(await SB(page, 'pengguna') || []).includes('bengkel'), 'the Pengguna sidebar still has Bengkel');
  const pola = FITUR ? /Fitur:/ : /tidak dipakai di mode/;
  await page.waitForFunction(p => new RegExp(p).test(document.querySelector('[data-fieldname="status_html"]')?.textContent || ''),
    pola.source, {timeout: 15000}).catch(() => fails.push('Setelan Kamera: no status line'));
  const kotak = await page.textContent('[data-fieldname="status_html"]').catch(() => '');
  if (FITUR) check(/Kunci API/.test(kotak), 'the status box does not point to Developer > Kunci API: ' + kotak.slice(0, 200));
  for (const label of ['Tes kirim ke grup', 'Pasang webhook']) {
    check((await page.locator(`button:has-text("${label}")`).count() > 0) === FITUR, `${label} button shown: ${!FITUR}`);
  }
  // never clicked: it spends a model call and posts to the group
  const simulasi = await page.locator('button:has-text("Simulasi salah baca")').count() > 0;
  check(simulasi === (MODE === 'tunggal'), `Simulasi salah baca button shown: ${simulasi}`);
  await page.screenshot({path: OUT + `developer_setelan_${MODE}.jpg`, quality: 70});
  if (HARAP.sb.includes('kunci-api')) {
    // Kunci API (bpt/kunci_api.py): each key set or empty with at most its last 4 characters, never a whole key
    await pergi(page, '/desk/kunci-api');
    const akar = '.page-container[data-page-route="kunci-api"]';
    await page.waitForSelector(akar + ' .bpt-kunci .kartu', {timeout: 15000}).catch(() => fails.push('Kunci API: no keys'));
    const isi = await page.textContent(akar).catch(() => '');
    check(await page.locator(akar + ' .bpt-kunci .kartu').count() === 6, 'Kunci API: not six keys: ' + isi.slice(0, 200));
    check(await page.locator(akar + ' .bpt-kunci .indicator-pill').count() === 6, 'Kunci API: a key without its status');
    check(await page.locator(akar + ' .page-actions button:has-text("Tes semua")').count() > 0, 'Kunci API: no Tes semua button');
    const kunci = JSON.parse(py('import json\nfrom bpt import kunci_api\nc = frappe.get_site_config()\nprint(json.dumps([c[k] for k in kunci_api.KUNCI if isinstance(c.get(k), str) and len(c[k]) > 4]))'));
    check(kunci.every(v => !isi.includes(v)), 'Kunci API shows a whole key');
    // typing in the dialog sends nothing (Frappe's password strength check posts every keyup otherwise)
    const kirim = [];
    page.on('request', r => /test_password_strength|kunci_api\.simpan/.test(r.url()) && kirim.push(r.url()));
    await page.locator(akar + ' .kartu .tombol .btn:last-child').first().click();  // Isi/Ganti, not Tes (a real call)
    await page.locator('.modal.show input[data-fieldname="pwd_sandi"]').waitFor({timeout: 10000});
    await page.locator('.modal.show input[data-fieldname="pwd_sandi"]').pressSequentially('bukan-sandi-uji', {delay: 20});
    await page.waitForTimeout(1500);
    check(!kirim.length, 'Kunci API dialog sent what was typed: ' + kirim.join(', '));
    await page.keyboard.press('Escape');
    await page.screenshot({path: OUT + `developer_kunci_${MODE}.jpg`, quality: 70});
    await dialog(page, 'Administrator kunci-api');
    await pergi(page, '/desk/setelan-kamera');
  }
  if (HARAP.sb.includes('setelan-akses')) {
    // Setelan Akses (bpt/akses.py): the page (not the Single DocType's form), nothing saved. It opens on "Per peran": one
    // role's switches, its count and the save bar following a click; then "Semua peran", 29 rows x 13 columns, Max chips
    await pergi(page, '/desk/setelan-akses');
    const akar = '.page-container[data-page-route="setelan-akses"]';
    await page.waitForSelector(akar + ' .peran', {timeout: 15000}).catch(() => fails.push('Setelan Akses: no roles'));
    check(await page.locator(akar + ' .peran').count() === 9, 'Setelan Akses: not 9 roles');
    // the role Pertamina reads "Pertamina Pusat" (setup.TERJEMAHAN); the other two of Pertamina's keep their names
    const nama = await page.locator(akar + ' .peran > span').allTextContents();
    check(nama.slice(0, 3).join() === 'Pertamina Pusat,Pertamina MOR,Admin Pertamina', 'Setelan Akses: role names ' + nama);
    await page.locator(akar + ' .peran[data-peran="SPBE User"]').click();
    const tutup = Number(py('from bpt import akses\nprint(len(akses.TANPA_CAKUPAN.get("SPBE User", {})))'));
    const saklar = page.locator(akar + ' .isi-peran input[role="switch"]');
    check(await saklar.count() === 29 - tutup, `Setelan Akses: SPBE User has ${await saklar.count()} switches, not ${29 - tutup}`);
    const jumlah = () => page.textContent(akar + ' .peran[data-peran="SPBE User"] small');
    const bisa = page.locator(akar + ' .isi-peran input[role="switch"]:not([disabled])').first();
    const semula = await jumlah();
    await bisa.click();
    check(await jumlah() !== semula, 'Setelan Akses: the role count ignored a switch');
    check(/^1 perubahan belum disimpan/.test(await page.textContent(akar + ' .hitung')), 'Setelan Akses: the save bar does not count the change');
    await page.screenshot({path: OUT + `developer_akses_peran_${MODE}.jpg`, quality: 70});
    await bisa.click();
    check(await jumlah() === semula && /tersimpan/.test(await page.textContent(akar + ' .hitung')), 'Setelan Akses: a change undone still counts');
    await page.locator(akar + ' .fio-tab button:has-text("Semua peran")').click();
    await page.waitForSelector(akar + ' .bpt-akses tbody input', {timeout: 15000}).catch(() => fails.push('Setelan Akses: no matrix'));
    const baris = await page.locator(akar + ' .bpt-akses tbody tr:not(.grup)').count();
    check(baris === 29, `Setelan Akses: ${baris} feature rows, not 29`);
    check(await page.locator(akar + ' .bpt-akses tbody input').count() === 29 * 13, 'Setelan Akses: not 29 x 13 checkboxes');
    check(await page.locator(akar + ' .bpt-akses .chip').count() === 7, 'Setelan Akses: not 7 Max chips');
    check(await page.locator(akar + ' .bpt-akses td.kunci input:not([disabled])').count() === 0, 'Setelan Akses: a locked column is editable');
    // a locked box shows no tick, and says why when clicked (Abel 2026-12-31)
    const sel = f => page.locator(`${akar} .bpt-akses tbody td:has(> input[aria-label^="SPBE User: ${f}"])`);
    check(!await sel('Stok, Barang, Gudang').locator('input').isChecked(), 'Setelan Akses: a locked box is ticked');
    await sel('Stok, Barang, Gudang').click();
    check(await page.locator('.desk-alert', {hasText: 'SPBE tidak pakai gudang'}).first().waitFor({timeout: 5000}).then(() => true, () => false), 'Setelan Akses: a locked box does not say why');
    check(await sel('CCTV Gate').locator('input').isEnabled(), 'Setelan Akses: CCTV Gate is locked for the SPBE User');
    const kunciMode = await page.locator(akar + ' .bpt-akses .catatan').count();
    check(kunciMode === (MODE === 'sumber' ? 2 : 0), `Setelan Akses: ${kunciMode} rows locked in ${MODE}`);
    check(await page.locator(akar + ' button:has-text("Kembalikan bawaan")').count() === 1 &&
      await page.locator(akar + ' button:has-text("Simpan")').count() === 1, 'Setelan Akses: no Kembalikan bawaan / Simpan');
    await page.screenshot({path: OUT + `developer_akses_${MODE}.jpg`, quality: 70});
    await dialog(page, 'Administrator setelan-akses');
    await pergi(page, '/desk/setelan-kamera');
  }
  if (HARAP.sb.includes('uji-model')) {
    // Uji Model (bpt/uji_model.py): one card per Setelan Kamera model; Baca without an image is a line, no call, no dialog
    await pergi(page, '/desk/uji-model');
    const akar = '.page-container[data-page-route="uji-model"]';
    await page.waitForSelector(akar + ' .bpt-uji .pilih', {timeout: 15000}).catch(() => fails.push('Uji Model: no models'));
    const jumlah = Number(py('from bpt import uji_model\nprint(len(uji_model.model_pilihan()))'));
    check(await page.locator(akar + ' .bpt-uji .pilih').count() === jumlah, `Uji Model: not ${jumlah} models`);
    check(await page.locator(akar + ' .bpt-uji .pilih .indicator-pill').count() === jumlah, 'Uji Model: a model without its price tag');
    const kirim = [];
    page.on('request', r => /uji_model\.uji/.test(r.url()) && kirim.push(r.url()));
    await page.locator(akar + ' .page-actions button:has-text("Baca")').click();
    await page.waitForTimeout(800);
    check(/Pilih gambar dulu/.test(await page.textContent(akar + ' .bpt-uji .pesan').catch(() => '')), 'Uji Model: no "Pilih gambar dulu."');
    check(!kirim.length, 'Uji Model called a model without an image');
    await page.screenshot({path: OUT + `developer_uji_${MODE}.jpg`, quality: 70});
    await dialog(page, 'Administrator uji-model');
    await pergi(page, '/desk/setelan-kamera');
  }
  await dialog(page, 'Administrator setelan-kamera');
  // a configured site would really post to the team's group: click only where Telegram is not set up
  if (FITUR && py('from bpt import baca_manual\nprint(baca_manual.terpasang())') === 'False') {
    await page.locator('button:has-text("Tes kirim ke grup")').first().click();
    await page.waitForSelector('.alert-message, #alert-container .alert', {timeout: 15000})
      .catch(() => fails.push('Tes kirim ke grup: no alert'));
    await page.screenshot({path: OUT + 'developer_tes.jpg', quality: 70});
  } else if (FITUR) console.log('Tes kirim ke grup: skipped (Telegram is set up here)');
  await dialog(page, 'Administrator setelan-kamera');
  if (FITUR) {
    // a value typed in the form is what the feature reads (integration); the site's own value put back after
    const lama = await page.evaluate(() => cur_frm.doc.batas_menit || '');
    await page.evaluate(async () => { cur_frm.set_value('batas_menit', '3'); await cur_frm.save(); });
    await page.waitForTimeout(1500);
    check(py('print(frappe.db.get_single_value("Setelan Kamera", "batas_menit"))') === '3', 'the form did not store batas_menit');
    check(py('from bpt import baca_manual\nprint(baca_manual._angka("bpt_kamera_batas_menit", 1))') === '3.0', 'baca_manual does not read the form');
    await page.evaluate(async v => { cur_frm.set_value('batas_menit', v); await cur_frm.save(); }, lama);
    await page.waitForTimeout(1000);
    await dialog(page, 'Administrator save');
  }
  for (const path of HARAP.buka) {
    await pergi(page, path);
    // a screen the user may not open goes back to the Desk home (Abel 2026-12-01), so check where it landed
    check(new URL(page.url()).pathname === path && !(await page.locator('text=Halaman tidak ditemukan').count()), `${path}: not found (${page.url()})`);
    await page.screenshot({path: OUT + `developer_${MODE}${path.replaceAll('/', '_')}.jpg`, quality: 60});
    await dialog(page, 'Administrator ' + path);
  }
  // the desktop icon opens the Developer sidebar's first link
  await pergi(page, '/desk');
  await page.locator('.desktop-icon:has-text("Developer"), [data-label="Developer"]').first().click({timeout: 15000})
    .catch(() => fails.push('no Developer tile on the desktop'));
  await page.waitForTimeout(3000);
  check(HARAP.tile.test(page.url()), 'the Developer tile opened ' + page.url());
  await page.screenshot({path: OUT + `developer_ikon_${MODE}.jpg`, quality: 70});
  await dialog(page, 'Administrator desk');
  await page.context().close();

  // a user without System Manager: nothing of it
  if (HARAP.lain) {
    page = await open(HARAP.lain, '/desk', {izin4xx: true});
    check(!(await page.evaluate(() => (frappe.boot.desktop_icons || []).some(i => i.label === 'Developer'))), `${HARAP.lain} has the Developer icon`);
    check((await SB(page, 'developer')) === null, `${HARAP.lain} has the Developer sidebar`);
    const st = await page.evaluate(async () => (await fetch('/api/method/bpt.baca_manual.status', {headers: {'X-Frappe-CSRF-Token': frappe.csrf_token}})).status);
    check(st === 403, `${HARAP.lain} called bpt.baca_manual.status: ` + st);
    page.errs.length = 0;  // the refused call above
    await dialog(page, HARAP.lain);
    await page.context().close();
  } else console.log('non-System-Manager: skipped (no such user here)');
} finally {
  for (const sid of sids) py(`frappe.db.delete("Sessions", {"sid": ${JSON.stringify(sid)}}); frappe.db.commit()`);
  await browser.close();
}
if (fails.length) { console.log(fails.join('\n')); process.exit(1); }
console.log('developer_desk: lulus');
