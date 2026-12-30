// Data Kendaraan in real Desk on bpt.localhost:8001 (Phase 4 Task 3; env CRAWL_SITE names another tunggal site, BPT_PORT another port). Needs
// `bench start` (web and socketio) and seed_demo's demo users. bpt.localhost is mode tunggal, where `bpt.spbe.kirim` is refused, so the SPBE data comes from
// `bench --site bpt.localhost execute bpt.spbe.isi_uji` (run by this script from the bench folder: SPBE-UJI1 in MOR 1,
// SPBE-UJI3 in MOR 3; their rows stay, rerunning adds visits). Each user signs in like `bench browse` (a session deleted
// at the end), as peta_desk.mjs does.
//   Pertamina: its boot has the "Data Kendaraan" desktop icon; /desk/data-kendaraan, picks SPBE-UJI3, a new visit stored meanwhile shows within 5 s without a reload,
//     then the same visit turned COMPLETED reads "Selesai" within 5 s; company names with `&` and a quote show as text;
//     the AMT column shows isi_uji's driver (a quote) as text, Durasi in minutes.
//   mor3: the select lists MOR 3's SPBEs only; bpt.spbe.data for SPBE-UJI1 answers empty lists.
//   Operator CNR (SPBE User, Task 7 2026-11-24): the icon; the select lists only the gate row linked to its SPBE site
//     (SPBE-UJI-CNR, linked here when no gate row is), its visits show; bpt.spbe.data for SPBE-UJI3 answers empty lists.
//   Gate photo (2026-12-21): the newest visit of CNR's gate row gets a sample photo and `simulasi` 1 (committed); mor3
//     sees the Foto masuk thumbnail (loaded, a /private/files URL) and the "Simulasi" pill, CNR's owner the pill only.
//   Pemilik MBD (a BPT-only owner): no Data Kendaraan icon, /desk/data-kendaraan goes back to the Desk home.
//   cloud.localhost (env CLOUD_SITE: another sumber site) as Administrator (extra 9 of Task 3): /desk/bengkel, "Tambah PC SPBE" opens the dialog with the SPBE
//     field; a bengkel row's "Tambah PC" with jenis SPBE shows it too. Nothing is created (the dialog is closed).
// Fails on any dialog, JS error or HTTP 4xx/5xx (but the owner's). Stills to out/kendaraan_*.jpg. Last line
// `kendaraan_desk: lulus`.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'bpt.localhost';  // a mode tunggal site with seed_demo's users
const py = (site, code) => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(site)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = (site, user) => py(site, `from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True  # the bench's own session: no OTP on the cloud (replikasi/akun.py)
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
const isi = kwargs => JSON.parse(execFileSync('bench', ['--site', SITE, 'execute', 'bpt.spbe.isi_uji', '--kwargs', JSON.stringify(kwargs)],
  {cwd: BENCH}).toString().trim().split('\n').pop());
const exe = process.env.BPT_CHROME || undefined;
mkdirSync(OUT, {recursive: true});
// BPT_HOST_IP (opt-in): *.localhost resolved to that address (tools.md), Host headers and cookies unchanged
const browser = await chromium.launch({executablePath: exe, headless: true, args: ['--use-angle=metal',
  ...(process.env.BPT_HOST_IP ? ['--host-resolver-rules=MAP *.localhost ' + process.env.BPT_HOST_IP] : [])]});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); }, sids = [];

// every dialog Frappe would show is recorded
const JAGA = `(() => { if (window.__dialog) return; window.__dialog = [];
  for (const n of ['msgprint', 'throw']) { const o = frappe[n]; frappe[n] = function (...a) { window.__dialog.push(String(a[0]?.message || a[0] || '')); return o.apply(this, a); }; } })()`;

async function open(site, user, path, {izin4xx = false} = {}) {
  const sid = login(site, user);
  sids.push([site, sid]);
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}});
  const page = await ctx.newPage();
  // a loaded dev machine can take over 30 s for a cold /app: KENDARAAN_NAV_MS raises the navigation timeout
  page.setDefaultNavigationTimeout(Number(process.env.KENDARAAN_NAV_MS) || 30000);
  page.errs = [];
  page.on('pageerror', e => page.errs.push('js: ' + e.message));
  page.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource|Unauthorized|403|404/.test(m.text()) && page.errs.push('console: ' + m.text()));
  page.on('response', r => r.status() >= 400 && !(izin4xx && r.status() < 500) && !/socket\.io/.test(r.url()) && page.errs.push(`http ${r.status()} ${r.url()}`));
  const base = `http://${site}:${process.env.BPT_PORT || 8001}`;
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
const opsi = page => page.$$eval('.bpt-kendaraan .pilih-spbe option', o => o.map(x => x.value));
const baris = page => page.$$eval('.bpt-kendaraan .kunjungan tr', rs => rs.slice(1).map(r => [...r.cells].map(c => c.textContent)));

try {
  isi({kode: 'SPBE-UJI1', mor: 'MOR 1'});
  isi({kode: 'SPBE-UJI3', mor: 'MOR 3'});

  // Pertamina: live per SPBE
  let page = await open(SITE, 'pertamina@contoh.test', '/desk/data-kendaraan');
  await page.waitForSelector('.bpt-kendaraan .pilih-spbe option', {state: 'attached', timeout: 30000});
  const semua = await opsi(page);
  check(semua.includes('SPBE-UJI1') && semua.includes('SPBE-UJI3'), 'Pertamina lists both test SPBEs: ' + semua);
  // in SPBE's menu since 2026-12-25 (its own tile before)
  check(await page.evaluate(() => (frappe.boot.workspace_sidebar_item?.spbe?.items || []).some(i => i.link_to === 'data-kendaraan')), 'Pertamina has no Kunjungan Truk in the SPBE menu');
  await page.selectOption('.bpt-kendaraan .pilih-spbe', 'SPBE-UJI3');
  await page.waitForFunction(() => document.querySelectorAll('.bpt-kendaraan .kunjungan tr').length > 1, null, {timeout: 10000})
    .catch(() => fails.push('SPBE-UJI3 shows no visit'));
  const pt = (await baris(page))[0]?.[1];
  check(pt === "PT Uji & Angkut 'Gas'", 'the company name shows as text: ' + pt);
  // the driver's name (2026-11-17) in its own column, as text; the duration beside Keluar
  const kepala = await page.$$eval('.bpt-kendaraan .kunjungan tr:first-child th', t => t.map(x => x.textContent));
  check(kepala[2] === 'AMT' && kepala[4] === 'Status' && kepala[7] === 'Durasi', 'the visit columns: ' + kepala);
  const supir = (await baris(page))[0]?.[2];
  check(supir === "Ujang Ma'ruf", "the driver's name shows as text: " + supir);
  check(/menit$/.test((await baris(page))[0]?.[7] || ''), 'no duration: ' + (await baris(page))[0]?.[7]);
  await page.evaluate(() => (window.__tanda = 1));
  await page.waitForTimeout(2500);  // the doc room is joined (doc_subscribe retried every 1.1 s)
  const baru = isi({kode: 'SPBE-UJI3', mor: 'MOR 3'}).pelat[0];
  const lihat = (plat, status) => page.waitForFunction(([p, s]) => [...document.querySelectorAll('.bpt-kendaraan .kunjungan tr')]
    .some(r => r.cells[0]?.textContent === p && (!s || r.cells[4]?.textContent === s)), [plat, status], {timeout: 5000}).then(() => true, () => false);
  check(await lihat(baru), `the new visit ${baru} did not show within 5 s (socketio running?)`);
  // a gate event reaches the room but does not refetch the visits; the visit after it does (below)
  let muat = 0;
  const hitung = r => /bpt\.spbe\.data/.test(r.url()) && muat++;
  await page.evaluate(() => { window.__kabar = []; frappe.realtime.on('bpt_spbe', e => window.__kabar.push(e)); });
  page.on('request', hitung);
  py(SITE, 'from bpt import kejadian\nfrappe.set_user("Administrator"); kejadian.isi_uji("SPBE-UJI3", baru=1); print("ok")');
  await page.waitForFunction(() => window.__kabar.length, null, {timeout: 5000}).catch(() => fails.push('no bpt_spbe message for a gate event'));
  await page.waitForTimeout(1000);
  const pesan = await page.evaluate(() => window.__kabar.map(e => `${e.spbe} ${e.kejadian}`).join());
  check(pesan === 'SPBE-UJI3 1' && muat === 0, `a gate event: ${pesan}, spbe.data called ${muat} times`);
  check(await page.evaluate(() => window.__tanda === 1), 'the page reloaded');
  await page.screenshot({path: OUT + 'kendaraan_pertamina.jpg', type: 'jpeg', quality: 85});
  isi({kode: 'SPBE-UJI3', mor: 'MOR 3', perbarui: 1});
  check(await lihat(baru, 'Selesai'), `${baru} did not turn Selesai within 5 s`);
  check(muat > 0, 'a visit did not refetch spbe.data');
  page.off('request', hitung);
  check(await page.evaluate(() => window.__tanda === 1), 'the page reloaded');
  await page.screenshot({path: OUT + 'kendaraan_selesai.jpg', type: 'jpeg', quality: 85});
  await tutup(page, 'Pertamina');

  // mor3: its MOR only, another MOR's SPBE answers empty lists
  page = await open(SITE, 'mor3@contoh.test', '/desk/data-kendaraan');
  await page.waitForSelector('.bpt-kendaraan .pilih-spbe option', {state: 'attached', timeout: 30000});
  const mor = await opsi(page);
  check(mor.includes('SPBE-UJI3') && !mor.includes('SPBE-UJI1'), 'mor3 lists MOR 3 only: ' + mor);
  check(await page.$$eval('.bpt-kendaraan .pilih-spbe option', o => o.every(x => x.textContent.endsWith('(MOR 3)'))), 'mor3 sees another MOR');
  const lain = await page.evaluate(() => frappe.call({method: 'bpt.spbe.data', type: 'GET', args: {spbe: 'SPBE-UJI1'}}).then(r => r.message));
  check(lain && !lain.kunjungan.length && !lain.kendaraan.length, 'mor3 reads SPBE-UJI1: ' + JSON.stringify(lain).slice(0, 200));
  await page.screenshot({path: OUT + 'kendaraan_mor3.jpg', type: 'jpeg', quality: 85});
  await tutup(page, 'mor3');

  // an SPBE's operator: its own SPBE only (the gate row linked to its SPBE site)
  isi({kode: 'SPBE-UJI-CNR', mor: 'MOR 3'});
  const milik = py(SITE, `frappe.set_user("Administrator"); pf = "PT Chunur"
k = frappe.db.get_value("SPBE", {"plant_floor": pf})
if not k:
    d = frappe.get_doc("SPBE", "SPBE-UJI-CNR"); d.plant_floor = pf; d.save(ignore_permissions=True); frappe.db.commit(); k = d.name
print(k)`);
  page = await open(SITE, 'operator@chunur.test', '/desk/data-kendaraan');
  await page.waitForSelector('.bpt-kendaraan .pilih-spbe option', {state: 'attached', timeout: 30000});
  check(JSON.stringify(await opsi(page)) === JSON.stringify([milik]), `operator CNR lists only ${milik}: ` + await opsi(page));
  check(await page.evaluate(() => (frappe.boot.workspace_sidebar_item?.spbe?.items || []).some(i => i.link_to === 'data-kendaraan')), 'operator CNR has no Kunjungan Truk in the SPBE menu');
  if (milik === 'SPBE-UJI-CNR')
    await page.waitForFunction(() => document.querySelectorAll('.bpt-kendaraan .kunjungan tr').length > 1, null, {timeout: 10000})
      .catch(() => fails.push('operator CNR sees no visit of its SPBE'));
  const asing = await page.evaluate(() => frappe.call({method: 'bpt.spbe.data', type: 'GET', args: {spbe: 'SPBE-UJI3'}}).then(r => r.message));
  check(asing && !asing.kunjungan.length && !asing.kendaraan.length && asing.pilih === null, 'operator CNR reads SPBE-UJI3: ' + JSON.stringify(asing).slice(0, 200));
  await page.screenshot({path: OUT + 'kendaraan_operator_cnr.jpg', type: 'jpeg', quality: 85});
  await tutup(page, 'operator CNR');

  // the gate CCTV photo (2026-12-21): the newest visit of CNR's gate row gets a sample photo and the simulation mark
  // (committed, rows stay); mor3 (CCTV rule) sees the thumbnail, CNR's owner (outside it) none, both the "Simulasi" pill
  const fotoPlat = py(SITE, `frappe.set_user("Administrator")
from bpt.spbe_live import _foto
v = frappe.get_all("Kunjungan SPBE", filters={"spbe": ${JSON.stringify(milik)}}, fields=["name", "plate"], order_by="creation desc", limit=1)[0]
url = _foto(v.name, "foto_masuk")
frappe.db.set_value("Kunjungan SPBE", v.name, {"foto_masuk": url, "foto_keluar": None, "simulasi": 1}, update_modified=False)
frappe.db.commit(); print(v.plate)`);
  const barisFoto = (page) => page.waitForFunction((p) => {
    const r = [...document.querySelectorAll('.bpt-kendaraan .kunjungan tr')].find(x => x.cells[0]?.textContent === p);
    return r && {status: r.cells[4].textContent, img: !!r.cells[8].querySelector('a.dk-foto img'),
      muat: r.cells[8].querySelector('img')?.naturalWidth || 0, keluar: !!r.cells[9].querySelector('img'), href: r.cells[8].querySelector('a')?.getAttribute('href') || ''};
  }, fotoPlat, {timeout: 15000}).then(h => h.jsonValue(), () => null);
  const kepalaFoto = (page) => page.$$eval('.bpt-kendaraan .kunjungan tr:first-child th', t => t.map(x => x.textContent));
  page = await open(SITE, 'mor3@contoh.test', '/desk/data-kendaraan');
  await page.waitForSelector('.bpt-kendaraan .pilih-spbe option', {state: 'attached', timeout: 30000});
  await page.selectOption('.bpt-kendaraan .pilih-spbe', milik);
  // the table is redrawn after spbe.data answers; reading it at once raced that call
  await page.waitForFunction(() => document.querySelectorAll('.bpt-kendaraan .kunjungan tr:first-child th').length > 9, null, {timeout: 15000}).catch(() => {});
  const kf = await kepalaFoto(page);
  check(kf[8] === 'Foto masuk' && kf[9] === 'Foto keluar', 'the photo columns: ' + kf);
  await page.waitForFunction(() => [...document.querySelectorAll('.bpt-kendaraan .kunjungan img')].some(i => i.complete && i.naturalWidth), null, {timeout: 10000}).catch(() => {});
  const fm = await barisFoto(page);
  check(fm && fm.img && fm.muat > 0 && /^\/private\/files\//.test(fm.href) && !fm.keluar, 'mor3: no loaded gate photo thumbnail: ' + JSON.stringify(fm));
  check(fm && /Simulasi/.test(fm.status), 'mor3: no Simulasi pill: ' + JSON.stringify(fm));
  await page.screenshot({path: OUT + 'kendaraan_foto_mor3.jpg', type: 'jpeg', quality: 85});
  await tutup(page, 'mor3 (foto)');
  page = await open(SITE, 'pemilik@sumedang.test', '/desk/data-kendaraan');
  await page.waitForSelector('.bpt-kendaraan .pilih-spbe option', {state: 'attached', timeout: 30000});
  const fp = await barisFoto(page);
  check(fp && !fp.img && /Simulasi/.test(fp.status), 'owner CNR: a photo shown or no Simulasi pill: ' + JSON.stringify(fp));
  await page.screenshot({path: OUT + 'kendaraan_foto_pemilik.jpg', type: 'jpeg', quality: 85});
  await tutup(page, 'owner CNR (foto)');

  // a BPT-only owner: no icon, the page sends it back to the Desk home (Abel 2026-12-01: no "not found" page)
  page = await open(SITE, 'pemilik@mebidangro.test', '/desk', {izin4xx: true});
  check(!(await page.evaluate(() => (frappe.boot.workspace_sidebar_item?.spbe?.items || []).some(i => i.link_to === 'data-kendaraan'))), 'the owner has Kunjungan Truk in a menu');
  await page.goto(`http://${SITE}:${process.env.BPT_PORT || 8001}/desk/data-kendaraan`);
  await page.waitForTimeout(3000);
  const teks = await page.evaluate(() => document.querySelector('.page-container:not([style*="display: none"]) .page-content, .page-container:not([style*="display: none"])')?.innerText || '');
  check(new URL(page.url()).pathname === '/desk' && !(await page.$('.bpt-kendaraan')), 'the owner opened Data Kendaraan: ' + page.url() + ' ' + teks.slice(0, 120));
  await page.screenshot({path: OUT + 'kendaraan_pemilik.jpg', type: 'jpeg', quality: 85});
  page.errs = page.errs.filter(e => !e.startsWith('http 4'));
  await page.context().close();

  // cloud: the Bengkel page's PC SPBE section and dialog (extra 9)
  page = await open(process.env.CLOUD_SITE || 'cloud.localhost', 'Administrator', '/desk/bengkel');
  // the PT list's toolbar holds both buttons since the page's PT list and PT view (2026-12-18)
  await page.waitForSelector('.bpt-bengkel .kartu-pt [data-a="pcspbe"]', {timeout: 30000});
  await page.click('.bpt-bengkel .kartu-pt [data-a="pcspbe"]');
  const dlg = '.modal.show [data-fieldname="lokasi"]';
  await page.waitForSelector(dlg, {timeout: 10000}).catch(() => fails.push('Tambah PC SPBE: no SPBE field'));
  check(await page.isVisible(dlg), 'Tambah PC SPBE: the SPBE field is hidden');
  await page.screenshot({path: OUT + 'kendaraan_bengkel_spbe.jpg', type: 'jpeg', quality: 85});
  const tutupDialog = async () => {  // its own secondary button (Batal), as a user closes it
    await page.click('.modal.show .btn-modal-secondary');
    await page.waitForSelector('.modal.show', {state: 'detached', timeout: 5000}).catch(() => {});
    await page.waitForTimeout(500);
  };
  await tutupDialog();
  // Daftar SPBE (Task 7): its SPBE (lokasi) pick; closed, nothing registered
  await page.click('.bpt-bengkel .kartu-pt [data-a="spbebaru"]');
  await page.waitForSelector('.modal.show [data-fieldname="plant_floor"] select', {timeout: 10000})
    .catch(() => fails.push('Daftar SPBE: no SPBE (lokasi) field'));
  await page.screenshot({path: OUT + 'kendaraan_daftar_spbe.jpg', type: 'jpeg', quality: 85});
  await page.click('.modal.show .btn-modal-close');  // this dialog has no Batal
  await page.waitForSelector('.modal.show', {state: 'detached', timeout: 5000}).catch(() => {});
  await page.waitForTimeout(500);
  // a BPT's own Tambah PC lives in its PT view now; bengkel_dua_desk.mjs walks that view
  await tutup(page, 'cloud Administrator');
} finally {
  await browser.close();
  for (const [site, sid] of sids)
    py(site, `from frappe.sessions import delete_session\ndelete_session(${JSON.stringify(sid)}, reason="kendaraan_desk.mjs")\nfrappe.db.commit(); print("ok")`);
}
console.log(fails.length ? 'FAIL\n- ' + fails.join('\n- ') : 'kendaraan_desk: lulus');
process.exitCode = fails.length ? 1 : 0;
