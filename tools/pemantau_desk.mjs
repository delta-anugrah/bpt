// The role Pemantau SPBE in real Desk (bpt.localhost:8001; env CRAWL_SITE another tunggal site, BPT_PORT another port, BPT_BENCH the bench).
// Needs `bench start` (web and socketio) and seed_demo. It gives the test SPBE SPBE-UJI3 a throwaway site for the run (with
// `kejadian.isi_uji`'s rows) and deletes that site and the account afterwards.
//   Administrator, on the User form: the role shows the SPBE field, its search offers SPBEs only, a save without one is
//     refused, two SPBEs saved, shown again on reopening, one taken away; the User list names them; Setelan Akses shows the role.
//   The account: one tile, SPBE's whole menu and every item of it opening; both SPBEs to choose from, then the one left; the cards
//     and rows our own account gets on Pantau SPBE, without the flags and the devices;
//     an event's dialog with its photo; the download; a new event within 5 s; no button that writes, every write and every
//     BPT or Developer screen refused, another SPBE's event, photo, document and day empty or refused.
//   Stills at 1440 and 390 px to out/pemantau-*.png (env PANTAU_OUT another folder).
// Fails on any dialog, JS or console error, or HTTP 4xx/5xx it did not ask for. Last line `pemantau_desk: lulus`.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = process.env.PANTAU_OUT || new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'bpt.localhost', WEB = `http://${SITE}:${process.env.BPT_PORT || 8001}`;
const UJI = 'SPBE-UJI3', LOKASI = 'SPBE Uji Pemantau', AKUN = 'pemantau-desk@contoh.test';
const py = code => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe, json\nfrappe.init(site=${JSON.stringify(SITE)}, sites_path=".")\nfrappe.connect()\nfrappe.set_user("Administrator")\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = user => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
const bersih = () => py(`frappe.db.set_value("SPBE", {"plant_floor": "${LOKASI}"}, "plant_floor", None)
if frappe.db.exists("User", "${AKUN}"):
    frappe.db.delete("User Permission", {"user": "${AKUN}"}); frappe.delete_doc("User", "${AKUN}", force=True, ignore_permissions=True, delete_permanently=True)
if frappe.db.exists("Plant Floor", "${LOKASI}"): frappe.delete_doc("Plant Floor", "${LOKASI}", force=True, ignore_permissions=True, delete_permanently=True)
frappe.db.commit(); print("ok")`);
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true});
const fails = [], sids = [];
let uji;
const check = (ok, what) => { if (!ok) { fails.push(what); console.log('GAGAL ' + what); } };
const sama = (a, b, what) => check(JSON.stringify(a) === JSON.stringify(b), `${what}: ${JSON.stringify(a)}, not ${JSON.stringify(b)}`);

async function buka(user, path, lebar = 1440) {
  const sid = login(user);
  sids.push(sid);
  const ctx = await browser.newContext({viewport: {width: lebar, height: 900}, acceptDownloads: true});
  await ctx.addCookies([{name: 'sid', value: sid, url: WEB}]);
  const p = await ctx.newPage();
  p.setDefaultTimeout(20000); p.setDefaultNavigationTimeout(Number(process.env.DESK_NAV_MS) || 60000);
  p.errs = []; p.boleh = null;  // `boleh`: a failure this test makes on purpose
  p.on('pageerror', e => p.errs.push('js: ' + e.message));
  p.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource/.test(m.text()) && p.errs.push('console: ' + m.text()));
  p.on('response', r => r.status() >= 400 && !/socket\.io/.test(r.url()) && !p.boleh?.test(r.url()) && p.errs.push(`http ${r.status()} ${r.url()}`));
  await p.addInitScript(() => { try { localStorage.setItem('bpt_panduan', 'x'); } catch (e) {} });
  await p.goto(WEB + path);
  await p.waitForFunction(() => window.frappe?.csrf_token && frappe.boot?.user);
  return p;
}
const tutup = async (p, siapa) => { check(!p.errs.length, `${siapa}: ${p.errs.join(' | ').slice(0, 600)}`); await p.context().close(); };
const siap = p => p.waitForTimeout(400).then(() => p.waitForFunction(() => {
  const r = document.querySelector('.bpt-pantau');
  return r && !r.querySelector('.pt-kartu .bpt-memuat, .kj-lembar:not([hidden]) .bpt-memuat') && r.querySelectorAll('.pt-ubin').length === 5 && !frappe.request.ajax_count;
}, null, {timeout: 60000}));
const minta = (p, m, a = {}) => p.evaluate(([m, a]) => fetch('/api/method/' + m + '?' + new URLSearchParams(a)).then(async r => ({s: r.status, d: r.ok ? (await r.json()).message : null})), [m, a]);
const chip = p => p.$$eval('[data-fieldname="bpt_pantau"] .tb-selected-value', x => x.map(e => e.innerText.trim()).filter(Boolean));
const simpan = async p => { await p.locator('.page-actions .primary-action:visible').click(); await p.waitForTimeout(500); };
async function pilih(p, nama) {
  const i = p.locator('[data-fieldname="bpt_pantau"] input');
  await i.click(); await i.fill(nama);
  await p.locator('[data-fieldname="bpt_pantau"] [role="option"]', {hasText: nama}).first().click();
  await p.waitForFunction(n => [...document.querySelectorAll('[data-fieldname="bpt_pantau"] .tb-selected-value')].some(e => e.innerText.includes(n)), nama);
}

try {
  bersih();
  uji = JSON.parse(py(`from bpt import kejadian
hasil = kejadian.isi_uji("${UJI}")
cnr = frappe.db.get_value("Plant Floor", {"bpt_kode": "CNR"}, ["name", "company"], as_dict=True)
frappe.get_doc({"doctype": "Plant Floor", "floor_name": "${LOKASI}", "company": cnr.company, "bpt_kode": "UJPT", "bpt_jenis": "SPBE", "bpt_mor": "MOR 3"}).insert()
frappe.db.set_value("SPBE", "${UJI}", "plant_floor", "${LOKASI}")
foto = frappe.get_all("Kejadian Gate SPBE", {"spbe": "${UJI}", "foto_cctv": ("is", "set")}, ["name", "foto_cctv"], limit=1)[0]
import io  # a photo of its own: the sample ones are one file shared by several SPBEs
from PIL import Image
b = io.BytesIO(); Image.frombytes("RGB", (64, 48), frappe.utils.random_string(9216).encode()).save(b, "PNG")
f = frappe.get_doc({"doctype": "File", "file_name": "pemantau-uji.png", "content": b.getvalue(), "is_private": 1, "attached_to_doctype": "Kejadian Gate SPBE", "attached_to_name": foto.name, "attached_to_field": "foto_cctv"}).insert()
semula = foto.foto_cctv; foto.foto_cctv = f.file_url
frappe.db.set_value("Kejadian Gate SPBE", foto.name, "foto_cctv", f.file_url)
lain = frappe.get_all("SPBE", {"plant_floor": ("not in", ["${LOKASI}", cnr.name])}, pluck="name", limit=1)[0]
milik = frappe.db.get_value("SPBE", {"plant_floor": cnr.name})
bpt = frappe.get_all("Plant Floor", {"bpt_jenis": "BPT"}, pluck="name", limit=1)[0]
frappe.db.commit(); print(json.dumps({**hasil, "cnr": cnr.name, "foto": foto, "berkas": f.name, "semula": semula, "lain": lain, "gerbang": milik, "bpt": bpt}))`));
  const kemarin = uji.kemarin;

  // ---- the User form
  let p = await buka('Administrator', '/desk/user/new');
  await p.waitForFunction(() => window.cur_frm?.doctype === 'User' && cur_frm.fields_dict.bpt_peran);
  await p.locator('[data-fieldname="email"] input:visible').first().fill(AKUN);
  await p.locator('[data-fieldname="first_name"] input:visible').first().fill('Pemantau Uji');
  check(!await p.locator('[data-fieldname="bpt_pantau"] input').isVisible(), 'the SPBE field shows before the role is chosen');
  await p.locator('[data-fieldname="bpt_peran"] select').selectOption('Pemantau SPBE');
  await p.locator('[data-fieldname="bpt_pantau"] input').waitFor({state: 'visible'});
  check(!await p.locator('[data-fieldname="bpt_perusahaan"] input').isVisible(), 'the company field shows for a Pemantau SPBE');
  await simpan(p);
  check(await p.evaluate(() => cur_frm.is_new()), 'saved without an SPBE');
  await p.evaluate(() => { frappe.hide_msgprint?.(); }); await p.waitForTimeout(400);
  await p.locator('[data-fieldname="bpt_pantau"] input').fill(uji.bpt.slice(0, 12)); await p.waitForTimeout(1500);
  check(!await p.locator('[data-fieldname="bpt_pantau"] [role="option"]', {hasText: uji.bpt}).count(), `the search offers a BPT: ${uji.bpt}`);
  await pilih(p, uji.cnr); await pilih(p, LOKASI);
  await p.screenshot({path: `${OUT}/pemantau-form.png`});
  await simpan(p);
  await p.waitForFunction(() => cur_frm && !cur_frm.is_new() && !cur_frm.is_dirty());
  await p.goto(`${WEB}/desk/user/${AKUN}`);
  await p.waitForFunction(() => window.cur_frm?.doc?.bpt_peran === 'Pemantau SPBE' && !frappe.request.ajax_count); await p.waitForTimeout(500);
  sama((await chip(p)).sort(), [uji.cnr, LOKASI].sort(), 'the form reopened');
  await p.screenshot({path: `${OUT}/pemantau-form-lagi.png`});
  const daftar = await p.evaluate(u => frappe.xcall('bpt.pengguna.daftar', {users: JSON.stringify([u])}), AKUN);
  check(daftar[AKUN].peran === 'Pemantau SPBE' && daftar[AKUN].pt.includes(LOKASI), `the User list: ${JSON.stringify(daftar)}`);
  await p.goto(`${WEB}/desk/setelan-akses`);
  await p.locator('.peran[data-peran="Pemantau SPBE"]').click(); await p.waitForTimeout(400);
  await p.screenshot({path: `${OUT}/pemantau-akses.png`, fullPage: true});
  const saklar = await p.evaluate(() => [...document.querySelectorAll('input[type=checkbox]')].filter(c => /^Pemantau SPBE: /.test(c.title) && c.checked).map(c => c.title.slice(15)));
  sama(saklar, JSON.parse(py(`from bpt import akses\nprint(json.dumps([v for k, v in akses.FITUR.items() if k in akses.BAWAAN["Pemantau SPBE"]]))`)), 'its switches');

  // ---- the account: home, tile, page
  let q = await buka(AKUN, '/desk');
  await q.waitForTimeout(1500);
  sama(await q.evaluate(() => frappe.boot.desktop_icons.filter(i => !i.hidden).map(i => i.label)), ['SPBE'], 'its tiles');
  await q.screenshot({path: `${OUT}/pemantau-beranda.png`});
  await q.locator('a:visible, .desktop-icon:visible', {hasText: 'SPBE'}).first().click();
  await q.waitForFunction(() => frappe.get_route()[0] === 'spbe-live');
  const menu = await q.evaluate(() => Object.values(frappe.boot.workspace_sidebar_item).flatMap(s => s.items).filter(i => i.type === 'Link').map(i => i.link_to));
  sama(menu, ['spbe-live', 'cctv-gate', 'data-kendaraan', 'kejadian-gate', 'wajah-gagal', 'laporan-spbe', 'pantau-spbe', 'dokumen-spa-lo', 'master-spbe', 'master-spbe', 'master-spbe', 'Plant Floor', 'SPBE', 'Workstation', 'Downtime Entry'], 'its menus');
  // each opens without an error, and offers nothing that writes
  for (const m of new Set(menu)) {
    const jalur = {'Plant Floor': 'plant-floor/view/list', SPBE: 'spbe', Workstation: 'workstation/view/list', 'Downtime Entry': 'downtime-entry'}[m] || m;
    await q.goto(`${WEB}/desk/${jalur}`); await q.waitForFunction(() => window.frappe?.boot?.user && document.querySelector('.page-container') && !frappe.request.ajax_count); await q.waitForTimeout(1500);
    check(await q.evaluate(m => (frappe.get_route()[0] === m || frappe.get_route()[1] === m), m), `/desk/${jalur} went to ${await q.evaluate(() => frappe.get_route_str())}`);
    const tulis = await q.$$eval('button:visible, .btn:visible', x => x.map(e => e.innerText.trim()).filter(t => /^(Tambah|Buat|Import|Simulasi|Batalkan|Ubah|Hapus|Tandai)\b/.test(t))).catch(() => []);
    sama(tulis, [], `/desk/${jalur}: buttons that write`);
    await q.screenshot({path: `${OUT}/pemantau-menu-${m.replace(/ /g, '-')}.png`});
  }
  await q.goto(`${WEB}/desk/pantau-spbe`); await siap(q);
  sama((await q.$$eval('.pt-spbe option', o => o.map(x => x.value))).sort(), [uji.gerbang, UJI].sort(), 'its SPBEs');
  await q.goto(`${WEB}/desk/pantau-spbe?spbe=${UJI}&tanggal=${kemarin}&tab=tanpa`); await siap(q);
  await q.screenshot({path: `${OUT}/pemantau-1440.png`, fullPage: true});
  // the same day as our own account's
  for (const a of [['ringkasan', {}], ...['waktu', 'periksa', 'tanpa', 'data', 'pakai', 'alat'].map(bagian => ['daftar', {bagian, per: 100}])]) {
    const arg = {spbe: UJI, tanggal: kemarin, ...a[1]};
    const [x, y] = [await minta(q, 'bpt.pantau.' + a[0], arg), await minta(p, 'bpt.pantau.' + a[0], arg)];
    delete x.d?.spbe; delete y.d?.spbe;
    // the flags and the devices are our team's only
    if (a[0] === 'ringkasan') { check(y.d.tanda.length && y.d.pc.length + y.d.kartu.length > 5, 'nothing to hide'); Object.assign(y.d, {tanda: [], pc: [], kartu: y.d.kartu.filter(k => k.kunci !== 'alat')}); }
    if (a[1].bagian === 'alat') { check(y.d.total > 0, 'no devices to hide'); sama([x.d.total, x.d.baris], [0, []], 'the devices'); continue; }
    if (a[1].bagian === 'waktu') { y.d.baris = y.d.baris.filter(b => b.jenis !== 'alat'); y.d.opsi.jenis = y.d.opsi.jenis.filter(j => j[0] !== 'alat'); y.d.total = y.d.baris.length; }
    sama(x, y, `${a[0]} ${a[1].bagian || ''} against our own`);
  }
  sama([await q.locator('.pt-bendera').count(), await q.locator('[data-kartu="alat"]').count(), await q.locator('[data-tab]').count()], [0, 0, 5], 'flags, device card, tabs');
  await q.goto(`${WEB}/desk/pantau-spbe?spbe=${UJI}&tanggal=${kemarin}&tab=alat`); await siap(q);
  check(await q.locator('[data-tab="waktu"].aktif').count() === 1, 'a link to the devices opens the timeline');
  await q.goto(`${WEB}/desk/pantau-spbe?spbe=${UJI}&tanggal=${kemarin}&tab=tanpa`); await siap(q);
  // an event's dialog and its photo
  await q.locator('.bpt-pantau .kj-lembar:not([hidden]) .kj-baris').first().click();
  await q.locator('.modal.show .kj-rinci').waitFor(); await q.waitForTimeout(800);
  await q.screenshot({path: `${OUT}/pemantau-kejadian.png`});
  const warna = sel => q.$$eval(sel + ' .fio-status', x => x.map(e => [e.textContent, e.className.replace('fio-status', '').trim()]));
  check((await warna('.modal.show .fio-pasang')).some(([t, w]) => t.startsWith('Tanpa proses') && w === 'negatif'), 'the event dialog has no colour');
  check((await warna('.bpt-pantau .kj-lembar:not([hidden]) .fio-tabel')).some(([t, w]) => t.startsWith('Bukan dari aplikasi') && w === 'negatif'), 'what opened the barrier has no colour');
  await q.keyboard.press('Escape');
  const ambil = u => q.evaluate(u => fetch(u).then(r => r.status), u);
  sama(await ambil(uji.foto.foto_cctv), 200, 'a gate photo of its own SPBE');
  const r = await minta(q, 'bpt.kejadian.rinci', {id: uji.foto.name});
  check(r.d?.foto?.cctv === uji.foto.foto_cctv, `rinci: ${JSON.stringify(r).slice(0, 200)}`);
  // the download
  const [unduhan] = await Promise.all([q.waitForEvent('download', {timeout: 60000}), (async () => {
    await q.locator('.bpt-pantau .pt-unduh button').first().click();
    await q.locator('.bpt-pantau .pt-unduh :is(a, button, li):visible', {hasText: 'Excel'}).last().click();
  })()]);
  check(/^Laporan-Harian-.*\.xlsx$/.test(unduhan.suggestedFilename()), `the download: ${unduhan.suggestedFilename()}`);
  // live
  await q.goto(`${WEB}/desk/pantau-spbe?spbe=${UJI}&tab=periksa`); await siap(q); await q.waitForTimeout(2500);
  const {plat} = JSON.parse(py(`from bpt import kejadian\nprint(json.dumps(kejadian.isi_uji("${UJI}", baru=1)))`));
  check(await q.waitForFunction(x => document.querySelector('.bpt-pantau .kj-lembar:not([hidden]) .kj-tabel').textContent.includes(x), plat, {timeout: 5000}).then(() => true, () => false), `the new event ${plat} did not show within 5 s`);

  // ---- nothing else
  q.boleh = /./;
  sama((await minta(q, 'bpt.pantau.ringkasan', {spbe: uji.lain, tanggal: kemarin})).d?.kartu, [], `the day of ${uji.lain}`);
  const visit = (await minta(q, 'bpt.spbe.data', {spbe: uji.lain})).d;
  check(visit && !visit.kunjungan?.length && !visit.kendaraan?.length, `the visits of ${uji.lain}: ${JSON.stringify(visit).slice(0, 200)}`);
  for (const [m, a] of [['bpt.api.peta', {}], ['bpt.dasbor.data', {}], ['bpt.akses.daftar', {}], ['bpt.pengguna.daftar', {users: '[]'}],
    ['frappe.client.get_list', {doctype: 'Activity Log'}], ['frappe.client.get_list', {doctype: 'Retest Tabung'}], ['frappe.client.get_list', {doctype: 'Company'}], ['frappe.client.get_list', {doctype: 'Wajah Gagal SPBE'}],
    ['frappe.desk.reportview.export_query', {doctype: 'Kejadian Gate SPBE', file_format_type: 'CSV', fields: '["name"]'}]])
    check((await minta(q, m, a)).s === 403, `${m} ${JSON.stringify(a)} answers ${(await minta(q, m, a)).s}`);
  const asing = (await minta(q, 'frappe.client.get_list', {doctype: 'Kejadian Gate SPBE', fields: '["spbe"]', limit_page_length: 0})).d;
  check(asing.length && asing.every(x => [UJI, uji.gerbang].includes(x.spbe)), 'its event list holds another SPBE');
  for (const [m, a] of [['bpt.dokumen_spbe.buat', {spbe: UJI, type: 'LO', number: 'X/1', company_id: 'x', product: 'LPG_3KG', valid_from: '2026-01-01', valid_to: '2026-01-02'}], ['bpt.dokumen_spbe.batal', {name: 'x', alasan: 'uji tolak'}],
    ['bpt.spbe_live.simulasi', {spbe: 'UJBS'}], ['frappe.client.set_value', {doctype: 'SPBE', name: UJI, fieldname: 'nama_spbe', value: 'x'}]]) {
    const s = await q.evaluate(([m, a]) => fetch('/api/method/' + m, {method: 'POST', headers: {'X-Frappe-CSRF-Token': frappe.csrf_token}, body: new URLSearchParams(a)}).then(r => r.status), [m, a]);
    check(s === 403, `${m} answers ${s}`);
  }
  const dok = (await minta(q, 'frappe.client.get_list', {doctype: 'Dokumen SPBE', fields: '["spbe"]', limit_page_length: 0})).d;
  check(dok && dok.every(x => [UJI, uji.gerbang].includes(x.spbe)), 'its document list holds another SPBE');
  for (const h of ['bpt-live', 'setelan-akses', 'user', 'retest-tabung', 'alokasi-tabung']) {
    await q.goto(`${WEB}/desk/${h}`); await q.waitForFunction(() => window.frappe?.boot?.user); await q.waitForTimeout(1500);
    check(!await q.locator('.bpt-kejadian:not(.bpt-pantau):visible, .bpt-kendaraan:visible, .spbe-live-host:visible, .list-row:visible').count(), `/desk/${h} opens`);
  }
  await q.context().close();

  // ---- one SPBE taken away: gone at once, its photo and event too
  await p.goto(`${WEB}/desk/user/${AKUN}`);
  await p.waitForFunction(() => window.cur_frm?.doc?.bpt_peran === 'Pemantau SPBE' && !frappe.request.ajax_count); await p.waitForTimeout(500);
  await p.locator('[data-fieldname="bpt_pantau"] .tb-selected-value', {hasText: LOKASI}).locator('.btn-remove').click();
  await simpan(p);
  await p.waitForFunction(() => !cur_frm.is_dirty() && !frappe.request.ajax_count);
  await tutup(p, 'Administrator');
  q = await buka(AKUN, '/desk/pantau-spbe', 390);
  await siap(q);
  check(!await q.locator('.kj-label-spbe').isVisible(), 'a choice of one SPBE shows');
  check(await q.evaluate(() => document.scrollingElement.scrollWidth <= innerWidth), '390: the page scrolls sideways');
  await q.screenshot({path: `${OUT}/pemantau-390.png`, fullPage: true});
  q.boleh = /private\/files/;
  sama(await q.evaluate(u => fetch(u).then(r => r.status), uji.foto.foto_cctv), 403, 'the photo of an SPBE taken away');
  sama([(await minta(q, 'bpt.kejadian.rinci', {id: uji.foto.name})).d?.kejadian, (await minta(q, 'bpt.pantau.ringkasan', {spbe: UJI, tanggal: kemarin})).d?.kartu], [null, []], 'the SPBE taken away');
  await tutup(q, 'Pemantau SPBE');
} catch (e) {
  check(false, 'stopped: ' + e.stack.slice(0, 900));
} finally {
  await browser.close();
  py(`frappe.db.delete("Sessions", {"sid": ("in", ${JSON.stringify(sids.length ? sids : ['-'])})}); frappe.db.commit()`);
  if (uji) py(`frappe.db.set_value("Kejadian Gate SPBE", "${uji.foto.name}", "foto_cctv", "${uji.semula}"); frappe.delete_doc("File", "${uji.berkas}", force=True, ignore_permissions=True, delete_permanently=True); frappe.db.commit()`);
  bersih();
}
console.log(fails.length ? `pemantau_desk: ${fails.length} gagal` : 'pemantau_desk: lulus');
process.exit(fails.length ? 1 : 0);
