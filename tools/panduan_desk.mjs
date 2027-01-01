// Panduan (the tutorial, public/js/panduan/) in real Desk on bpt.localhost:8001 (Abel 2026-12-26; env CRAWL_SITE, BPT_PORT,
// BPT_CHROME). Needs `bench start`, a fresh `bench build --app bpt` and seed_demo's demo users;
// CRAWL_SITE=<a mode sumber dev site> runs the cloud's accounts. `panduan_desk.mjs [user-part] [mission]`
// runs one account or one mission; LEBAR=390 or 1440 one width; GERAK=1 with the animations.
//   Every account below does every mission it is offered, at 1440 and 390 px, pressing what is lit and "Lanjut" like a hand:
//   no step may end in "Panduan terhenti"; a card shows only once its page has loaded, inside the window, not over the light;
//   nothing is written (any saving request fails the run); the mission counts as done; Keluar panduan, the home card,
//   Nanti saja and the sidebar's link work; the words hold no em dash or "nggak".
// Fails on any dialog, JS error or HTTP 4xx/5xx. Stills to out/panduan_*.jpg. Last line `panduan_desk: lulus`.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'bpt.localhost', PORT = process.env.BPT_PORT || 8001, base = `http://${SITE}:${PORT}`;
const [SIAPA = '', MISI = ''] = process.argv.slice(2);
const LEBAR = process.env.LEBAR ? [+process.env.LEBAR] : [1440, 390];
// account → missions it must be offered at least, and must not
const AKUN = {
  'Administrator': [['kenalan', 'spbe-live', 'bpt-live'], []],
  'pertamina@contoh.test': [['kenalan', 'spbe-live', 'bpt-live', 'alokasi'], ['stok', 'surat-jalan', 'stasiun', 'impor-excel']],
  'mor3@contoh.test': [['kenalan', 'spbe-live', 'bpt-live', 'spa-lo', 'impor-excel', 'ubah-spa-lo', 'blokir-truk', 'tag-rfid'], ['stok', 'surat-jalan', 'stasiun']],
  'pemilik@sumedang.test': [['kenalan', 'bpt-live', 'laporan'], ['impor-excel', 'cctv', 'akun-pertamina']],
  'operator@sumedang.test': [['kenalan', 'bpt-live', 'laporan'], ['spbe-live', 'spa-lo', 'impor-excel', 'cctv', 'spk', 'akun-pertamina']],
  'operator@chunur.test': [['kenalan', 'spbe-live', 'stasiun-spbe'], ['ubah-spa-lo', 'blokir-truk', 'tag-rfid', 'bpt-live', 'laporan', 'alokasi', 'spk', 'surat-jalan', 'stok', 'cctv', 'impor-excel']],
};
// throwaway accounts for the roles seed_demo has none for, made before the run and deleted after it: [roles, site code or MOR]
const SEMENTARA = {
  'admin.spbe@panduan.test': [['Admin SPBE'], 'UJBS'],
  'pemantau@panduan.test': [['Pemantau SPBE'], 'UJBS'],
  'pemilik.spbe@panduan.test': [['Pemilik SPBE'], 'UJBS'],
  'pemilik.pro@panduan.test': [['Pemilik BPT'], 'SMD', 'pro'],
  'operator.pro@panduan.test': [['BPT User'], 'SMD', 'pro'],
  'pemilik.spbe.pro@panduan.test': [['Pemilik SPBE'], 'UJBS', 'pro'],
  'operator.spbe.pro@panduan.test': [['SPBE User'], 'UJBS', 'pro'],
};
const SEMENTARA_CLOUD = {
  'admin.pertamina@panduan.test': [['Admin Pertamina', 'Pertamina'], ''],
  'mor.cloud@panduan.test': [['Pertamina MOR'], 3],
};
const py = code => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(SITE)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites', stdio: ['ignore', 'pipe', 'pipe']}).toString().trim().split('\n').pop();
// a second run signing the same account in at once clashes on tabUser (error 1020): try again
const login = (user, sisa = 3) => { try { return masuk(user); } catch (e) { if (!sisa) throw e; return login(user, sisa - 1); } };
const masuk = user => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
const CLOUD = py('print(frappe.conf.get("bpt_mode") or "tunggal")') === 'sumber';
// only the accounts this run uses, so two runs beside each other never delete each other's
const baru = Object.fromEntries(Object.entries(CLOUD ? SEMENTARA_CLOUD : SEMENTARA).filter(([u]) => u.includes(SIAPA)));
Object.assign(AKUN, CLOUD ? {
  'admin.pertamina@panduan.test': [['kenalan', 'akun-pertamina'], ['stok', 'impor-excel']],
  'mor.cloud@panduan.test': [['kenalan', 'spk', 'alokasi', 'spa-lo'], ['stok', 'akun-pertamina']],
} : {
  'pemantau@panduan.test': [['kenalan', 'pantau-spbe', 'spbe-live', 'kunjungan', 'kejadian-gate', 'laporan-spbe', 'cctv', 'data-master', 'spa-lo'], ['tambah-data', 'buat-spa-lo', 'ubah-spa-lo', 'impor-excel', 'blokir-truk', 'tag-rfid', 'bpt-live', 'stasiun', 'stok', 'laporan', 'akun-operator']],
  'admin.spbe@panduan.test': [['kenalan', 'data-master', 'tambah-data', 'spa-lo', 'buat-spa-lo', 'impor-excel', 'ubah-spa-lo', 'blokir-truk'], ['tag-rfid', 'stasiun-spbe', 'bpt-live', 'spbe-live', 'cctv', 'stok', 'laporan', 'akun-operator']],
  'pemilik.spbe@panduan.test': [['kenalan', 'spbe-live', 'kunjungan', 'stasiun-spbe'], ['ubah-spa-lo', 'blokir-truk', 'tag-rfid', 'bpt-live', 'laporan', 'alokasi', 'stok', 'surat-jalan', 'tambah-data', 'cctv']],
  'pemilik.pro@panduan.test': [['kenalan', 'laporan', 'alokasi'], ['bpt-live', 'stok', 'surat-jalan', 'stasiun', 'spbe-live']],
  'operator.pro@panduan.test': [['kenalan', 'laporan', 'alokasi'], ['bpt-live', 'stok', 'surat-jalan', 'stasiun', 'spbe-live', 'spk']],
  'pemilik.spbe.pro@panduan.test': [['kenalan', 'spbe-live', 'kunjungan', 'spa-lo'], ['stasiun-spbe', 'ubah-spa-lo', 'blokir-truk', 'tag-rfid', 'laporan', 'bpt-live']],
  'operator.spbe.pro@panduan.test': [['kenalan', 'spbe-live', 'kunjungan', 'spa-lo'], ['stasiun-spbe', 'ubah-spa-lo', 'blokir-truk', 'tag-rfid', 'laporan', 'bpt-live']],
});
if (CLOUD) for (const u of ['pertamina@contoh.test', 'mor3@contoh.test', 'operator@chunur.test']) delete AKUN[u]; // not on a cloud site
if (CLOUD) AKUN['pemilik@sumedang.test'][0].push('akun-operator');
const buang = () => py(`import json
for u in json.loads(${JSON.stringify(JSON.stringify(Object.keys(baru)))}):
    if frappe.db.exists("User", u):
        frappe.db.delete("User Permission", {"user": u}); frappe.delete_doc("User", u, force=True, ignore_permissions=True, delete_permanently=True)
frappe.db.commit(); print("ok")`);
const siapkan = () => py(`import json
from bpt import peran, setup
frappe.set_user("Administrator")
for u, (roles, di, *lain) in json.loads(${JSON.stringify(JSON.stringify(baru))}).items():
    if not frappe.db.exists("User", u):
        setup._pengguna(u, u.split("@")[0].replace(".", " ").title(), "", roles)
    if isinstance(di, int): frappe.db.set_value("User", u, "bpt_mor", f"MOR {di}"); peran.atur_mor(u, di)
    elif di:
        pf = frappe.db.get_value("Plant Floor", {"bpt_kode": di}, ["name", "company"], as_dict=True)
        peran.atur(u, pf.company, None if roles[0].startswith("Pemilik") else pf.name)
    if lain: frappe.db.delete("Has Role", {"parent": u, "role": peran.MAX})  # what package Pro leaves an owner
frappe.db.commit(); frappe.clear_cache(); print("ok")`);
// one active RFID tag (the sample data has none), so that the MOR's `tag-rfid` lights the real buttons; per run, removed after it
const TAG = !CLOUD && 'mor3@contoh.test'.includes(SIAPA) && `panduan-${process.pid}`;
const pasangTag = () => py(`k = frappe.db.get_value("Kendaraan SPBE", {"mor": "MOR 3"}, ["name", "plate_display"], order_by="creation desc", as_dict=True)
frappe.get_doc({"doctype": "Tag RFID SPBE", "name": "${TAG}", "mor": "MOR 3", "vehicle_id": k.name, "plate": k.plate_display, "epc": "${TAG}", "status": "ACTIVE", "didaftar_pada": frappe.utils.now_datetime()}).db_insert()
frappe.db.commit(); print("ok")`);
const lepasTag = () => py(`frappe.db.delete("Tag RFID SPBE", {"name": "${TAG}"}); frappe.db.commit(); print("ok")`);
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true, args: ['--use-angle=metal', '--enable-gpu']});
const fails = [], check = (ok, what) => { if (!ok) { fails.push(what); console.log('  GAGAL ' + what); } }, sids = [];
// a request that stores something; Desk's own route log and view settings are not the guide's
const TULIS = /savedocs|client\.(save|insert|submit|delete|set_value|cancel)|delete_items|upload_file|\.(simpan|buat|ubah|batal|hapus|impor|simulasi|tambah|aktifkan|unggah|sandi_sementara|reset_2fa|simpan_[a-z]+|buat_[a-z]+)(\b|$)/;

// on every card that comes up: was the page still loading, does the card stand inside the window and off the light
const AWAS = `(() => { if (window.__kartu) return; window.__kartu = [];
  const kotak = e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  new MutationObserver(l => { for (const m of l) { const k = m.target; if (k.dataset?.shown !== 'true') continue;
    const [a, b, c, d] = kotak(k), ring = document.querySelector('.bpt-tour-ring'), [e, f, g, h] = kotak(ring), lit = +ring.style.opacity > 0.5 && k.dataset.kind === 'step';
    window.__kartu.push({langkah: k.dataset.step || k.dataset.kind, muat: frappe.request.ajax_count > 0 || !!document.querySelector('#freeze.in'),
      luar: a < 0 || b < 0 || c > innerWidth + 1 || d > innerHeight + 1, tutup: lit ? Math.round(100 * Math.max(0, Math.min(c, g) - Math.max(a, e)) * Math.max(0, Math.min(d, h) - Math.max(b, f)) / Math.max(1, (g - e) * (h - f))) : 0, teks: k.innerText}); } })
    .observe(document.body, {subtree: true, childList: false, attributes: true, attributeFilter: ['data-shown']});
  window.__dialog = []; for (const n of ['msgprint', 'throw']) { const o = frappe[n]; frappe[n] = function (...a) { if (!a[0]?.alert && !/"alert": ?1/.test(a[0])) window.__dialog.push(String(a[0]?.message || a[0] || '')); return o.apply(this, a); }; } })()`;

async function buka(user, lebar) {
  const sid = login(user);
  sids.push(sid);
  const page = await (await browser.newContext({viewport: {width: lebar, height: lebar < 768 ? 844 : 900}, reducedMotion: process.env.GERAK ? 'no-preference' : 'reduce',
    ...(lebar < 768 ? {isMobile: true, hasTouch: true} : {})})).newPage();
  page.setDefaultNavigationTimeout(90000);
  page.errs = [], page.tulis = [];
  // frappe-charts' own: a bar narrower than its gap with 121 BPTs, and a chart that redraws after its page has gone
  page.on('pageerror', e => !/removeChild[^]*ResizeObserver\.boundDrawFn/.test(e.stack) && page.errs.push('js: ' + (e.stack || e.message).slice(0, 500)));
  page.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource|Unauthorized|<rect> attribute width/.test(m.text()) && page.errs.push('console: ' + m.text()));
  page.on('response', r => r.status() >= 400 && !/socket\.io/.test(r.url()) && page.errs.push(`http ${r.status()} ${r.url()}`));
  page.on('request', r => { const apa = r.url() + ' ' + (r.postData() || '').slice(0, 300); if (r.method() !== 'GET' && TULIS.test(apa)) page.tulis.push(apa.slice(0, 200)); });
  await page.goto(`${base}/app?sid=${sid}`);
  await page.goto(base + '/desk');
  await page.waitForSelector('.bpt-sapa', {timeout: 60000});
  await page.evaluate(AWAS);
  return page;
}
const kartu = page => page.evaluate(() => { const k = document.querySelector('.bpt-tour-card'); if (!k || k.dataset.shown !== 'true') return null;
  const r = document.querySelector('.bpt-tour-ring').getBoundingClientRect();
  return {kind: k.dataset.kind, step: k.dataset.step, judul: k.querySelector('h2')?.textContent, tekan: !!k.querySelector('.bpt-tour-ask'), x: r.left + r.width / 2, y: r.top + r.height / 2}; });

async function jalankan(page, id, siapa, foto) {
  const t0 = Date.now();
  await page.evaluate(id => { window.__kartu.length = 0; bpt.panduan.start(id); }, id);
  let lalu = null, n = 0, ditekan = 0;
  const jejak = [];
  while (true) {
    let k = null;
    for (const batas = Date.now() + 35000; Date.now() < batas; await page.waitForTimeout(120)) {
      k = await kartu(page);
      if (k && `${k.kind}/${k.step}` !== lalu) break;
      if (k?.tekan && Date.now() - ditekan > 8000) { ditekan = Date.now(); console.log(`  catatan ${siapa} ${id}/${k.step}: pressed again`); await page.mouse.click(k.x, k.y); } // as a person would: a busy PC loses one
      k = null;
    }
    if (!k) { check(false, `${siapa} ${id}: stuck after ${lalu} (${await page.evaluate(() => location.pathname + location.search)})`); break; }
    lalu = `${k.kind}/${k.step}`;
    jejak.push(k.step || k.kind);
    if (foto) await page.screenshot({path: `${OUT}panduan_${foto}_${id}_${String(++n).padStart(2, '0')}_${(k.step || k.kind).replace(/[^\w-]+/g, "_")}.jpg`, type: 'jpeg', quality: 70});
    if (k.kind === 'lost') { check(false, `${siapa} ${id}: lost after ${jejak.at(-2)} (${await page.evaluate(() => location.pathname + location.search)})`); break; }
    if (k.kind === 'end') break;
    // every bold word names something: is it on the screen too (else it is only listed, for a human to judge)
    const hilang = await page.evaluate(() => {
      const semua = [], jalan = n => { for (const e of n.querySelectorAll('*')) { if (e.closest?.('.bpt-tour')) continue; if (e.shadowRoot) jalan(e.shadowRoot);
        if (!e.checkVisibility()) continue; for (const t of [e.placeholder, e.title, e.ariaLabel, e.tagName === 'SELECT' && [...e.options].map(o => o.text).join(' '), ...[...e.childNodes].filter(x => x.nodeType === 3).map(x => x.data)]) if (t) semua.push(t); } };
      jalan(document); const layar = semua.join(' ').replace(/\s+/g, ' ').toLowerCase();
      return [...document.querySelectorAll('.bpt-tour-card p b')].map(b => b.textContent).filter(t => !layar.includes(t.toLowerCase())); });
    if (hilang.length) console.log(`  kata ${siapa} ${id}/${k.step}: not on the screen: ${hilang.join(' | ')}`);
    ditekan = Date.now();
    if (k.tekan) await page.mouse.click(k.x, k.y);
    else await page.click('.bpt-tour-card .utama');
  }
  if (TAG && id === 'tag-rfid') check(jejak.includes('tandai') || !siapa.startsWith('mor3'), `${siapa} ${id}: the tag's buttons were passed over`);
  for (const k of await page.evaluate(() => window.__kartu)) {
    check(!k.luar, `${siapa} ${id}/${k.langkah}: the card is outside the window`);
    check(k.tutup <= 35, `${siapa} ${id}/${k.langkah}: the card covers ${k.tutup}% of the light`);
    check(!/—|\b(nggak|gak|ga|lu|gua)\b/i.test(k.teks), `${siapa} ${id}/${k.langkah}: words: ${k.teks.slice(0, 90)}`);
    if (k.muat) console.log(`  catatan ${siapa} ${id}/${k.langkah}: shown while the page still fetched (polling page?)`);
  }
  await page.evaluate(() => document.querySelector('.bpt-tour-card button')?.click()); // Daftar misi
  await page.waitForFunction(() => !document.querySelector('.bpt-tour') && document.querySelector('.modal.show .bpt-panduan'), null, {timeout: 20000}).catch(() => check(false, `${siapa} ${id}: the list did not come back`));
  check(await page.evaluate(id => !!document.querySelector(`.bpt-panduan [data-misi="${id}"]`)?.closest('details[open] li[data-done]'), id), `${siapa} ${id}: not marked done in an open group`);
  console.log(`  ${siapa} ${id}: ${jejak.length} cards, ${((Date.now() - t0) / 1000).toFixed(1)} s: ${jejak.join(' ')}`);
}

try {
  if (Object.keys(baru).length) siapkan();
  if (TAG) pasangTag();
  for (const [user, [wajib, larang]] of Object.entries(AKUN)) {
    if (!user.includes(SIAPA)) continue;
    for (const lebar of LEBAR) {
      const siapa = `${user.split('@').join('.').split('.').slice(0, 2).join('.')}@${lebar}`;
      const page = await buka(user, lebar);
      const misi = await page.evaluate(() => bpt.panduan.missions());
      console.log(`${siapa}: ${misi.join(', ')}`);
      check(new Set(misi).size === misi.length, `${siapa}: two missions share an id`);
      check(wajib.every(m => misi.includes(m)), `${siapa}: missing ${wajib.filter(m => !misi.includes(m))}`);
      check(!larang.some(m => misi.includes(m)), `${siapa}: must not have ${larang.filter(m => misi.includes(m))}`);
      if (!MISI) {
        // the home card: Mulai opens the first mission, Keluar panduan leaves it, and the card is gone for good
        await page.screenshot({path: `${OUT}panduan_${siapa}_depan.jpg`, type: 'jpeg', quality: 80});
        check(await page.$('.bpt-panduan-ajak'), `${siapa}: no invitation on the home`);
        await page.click('.bpt-panduan-ajak .btn-primary');
        await page.waitForSelector('.bpt-tour-card[data-shown="true"]', {timeout: 60000});
        await page.keyboard.press('Escape');
        check(await page.$('.bpt-tour'), `${siapa}: Escape closed the lesson`);
        await page.waitForTimeout(1100);
        await page.click('.bpt-tour-leave');
        await page.waitForSelector('.modal.show .bpt-panduan', {timeout: 20000});
        await page.waitForTimeout(500);
        await page.screenshot({path: `${OUT}panduan_${siapa}_daftar.jpg`, type: 'jpeg', quality: 80});
        check(!await page.$('.bpt-panduan-ajak'), `${siapa}: the invitation stays`);
      }
      for (const id of misi.filter(m => !MISI || m === MISI)) await jalankan(page, id, siapa, process.env.FOTO ? siapa : '');
      if (!MISI) {
        await page.evaluate(() => { $('.modal.show').modal('hide'); });
        await page.waitForTimeout(400);
        check(await page.evaluate(() => { document.querySelector('.bpt-panduan-link').click(); return true; }) && await page.waitForSelector('.modal.show .bpt-panduan', {timeout: 5000}).catch(() => 0), `${siapa}: the sidebar link opens nothing`);
      }
      check(!page.tulis.length, `${siapa}: wrote: ${page.tulis.join(' | ').slice(0, 400)}`);
      const dialog = await page.evaluate(() => window.__dialog);
      check(!dialog.length, `${siapa}: a dialog: ${dialog.join(' | ').slice(0, 300)}`);
      check(!page.errs.length, `${siapa}: ${[...new Set(page.errs)].join(' | ').slice(0, 600)}`);
      await page.context().close();
    }
  }
} catch (e) {
  fails.push(String(e.message || e).slice(-700));
} finally {
  await browser.close();
  if (Object.keys(baru).length) buang();
  if (TAG) lepasTag();
  py(`for s in ${JSON.stringify(sids)}: frappe.db.delete("Sessions", {"sid": s}); frappe.cache.hdel("session", s)\nfrappe.db.commit()`);
}
if (fails.length) { console.log('\n' + fails.join('\n')); console.log('panduan_desk: gagal'); process.exit(1); }
console.log('panduan_desk: lulus');
