// The Bengkel page's "one PT, a BPT and an SPBE" screens in real Desk (2026-12-17). Needs `bench start` and
// cloud.localhost (mode sumber, migrated: the Bengkel page is sumber only); env CRAWL_SITE names another sumber
// site (a *.localhost one), BPT_PORT (default 8001) its web port, BPT_BENCH the bench. Administrator signs in like
// `bench browse` (the bench's session flag, no OTP), as developer_desk.mjs does.
// It makes a throwaway PT (PT Uji Dua Lokasi, abbreviation UJ2, BPT UJ2B, its owner) through the bench, then on
// /desk/bengkel: the BPT's card shows "+ Tambah SPBE" and no chip; its dialog is prefilled (kode UJ2BS prefilled, UJ2S typed; the BPT's
// coordinates, MOR read-only); "Buat" makes the SPBE; the owner dialog opens with "akun yang sudah ada" ticked and the
// PT's owner e-mail; the first PC step is skipped; both cards carry "juga punya ..."; the chip switches the tab and
// finds the other card; a BPT card with a sibling has no "+ Tambah SPBE"; the Paket change asks first; Nonaktifkan on
// the SPBE card names that site and says the owner stays, only the SPBE card turns Nonaktif (the BPT's does not,
// the owner stays enabled), Aktifkan lagi puts it back.
// Everything it made goes at the end (also on failure, and before the run), except its Log Replikasi rows: that
// change log is the replication sequence (never edited by hand), so its rows naming the PT stay, and their number
// is printed. Fails on any Frappe dialog, JS error or
// HTTP 4xx/5xx. Stills to out/bengkel_dua_*.jpg. Last line `bengkel_dua_desk: lulus`.
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'cloud.localhost', PORT = process.env.BPT_PORT || '8001';
// it creates and deletes a PT, a user and their stations: a dev site only
if (!SITE.endsWith('.localhost')) { console.log(`bengkel_dua_desk: ${SITE} is not a *.localhost site`); process.exit(1); }
const py = code => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe, json\nfrappe.init(site=${JSON.stringify(SITE)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = user => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True  # the bench's own session: no OTP on the cloud (replikasi/akun.py)
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);

const PT = 'PT Uji Dua Lokasi', LANTAI_SPBE = PT + ' - SPBE', EMAIL = 'uji.dua.lokasi@example.test';
const BPT_KODE = 'UJ2B', SPBE_KODE = 'UJ2S', SARAN = 'UJ2BS'; // SARAN: the BPT's own code + S (saran_kode)

// what the run made: the PT's sites, their stations, the SPBE gate row, the Alokasi rows, the PCs, the owner
const BERSIHKAN = `
from frappe.sessions import clear_sessions
from frappe.twofactor import clear_default
PT, EMAIL = ${JSON.stringify(PT)}, ${JSON.stringify(EMAIL)}
assert PT.startswith("PT Uji "), PT  # never anything but this test's own PT
pfs = frappe.get_all("Plant Floor", filters={"company": PT}, pluck="name")
for n in frappe.get_all("Perangkat Lokasi", filters={"plant_floor": ("in", pfs or [""])}, pluck="name"):
	frappe.flags.bpt_perangkat = True
	frappe.delete_doc("Perangkat Lokasi", n, ignore_permissions=True, force=True)
	frappe.flags.bpt_perangkat = None
for n in frappe.get_all("Alokasi Tabung", filters={"plant_floor": ("in", pfs or [""])}, pluck="name"):
	frappe.delete_doc("Alokasi Tabung", n, ignore_permissions=True, force=True)
for n in frappe.get_all("SPBE", filters={"plant_floor": ("in", pfs or [""])}, pluck="name"):
	frappe.delete_doc("SPBE", n, ignore_permissions=True, force=True)
for n in frappe.get_all("Workstation", filters={"plant_floor": ("in", pfs or [""])}, pluck="name"):
	frappe.delete_doc("Workstation", n, ignore_permissions=True, force=True)
for n in pfs:
	frappe.delete_doc("Plant Floor", n, ignore_permissions=True, force=True)
for n in frappe.get_all("Warehouse", filters={"company": PT}, pluck="name"):
	frappe.delete_doc("Warehouse", n, ignore_permissions=True, force=True)
if frappe.db.exists("Company", PT):
	frappe.delete_doc("Company", PT, ignore_permissions=True, force=True)
for n in frappe.get_all("Contact", or_filters={"email_id": EMAIL, "user": EMAIL}, pluck="name", distinct=True):
	frappe.delete_doc("Contact", n, ignore_permissions=True, force=True)
if frappe.db.exists("User", EMAIL):
	clear_sessions(EMAIL, force=True)
	frappe.db.delete("Has Role", {"parent": EMAIL})
	frappe.db.delete("User Permission", {"user": EMAIL})
	frappe.delete_doc("User", EMAIL, ignore_permissions=True, force=True)
frappe.db.delete("Sessions", {"user": EMAIL})
clear_default(f"{EMAIL}_otplogin")
clear_default(f"{EMAIL}_otpsecret")
frappe.db.commit()
sisa = {"Company": frappe.db.count("Company", {"name": PT}), "Plant Floor": frappe.db.count("Plant Floor", {"company": PT}),
	"Warehouse": frappe.db.count("Warehouse", {"company": PT}), "User": frappe.db.count("User", {"name": EMAIL}),
	"SPBE": frappe.db.count("SPBE", {"name": ${JSON.stringify(SPBE_KODE)}}),
	"Alokasi Tabung": frappe.db.count("Alokasi Tabung", {"bpt": ("in", [PT, ${JSON.stringify(LANTAI_SPBE)}])})}
print(json.dumps({k: v for k, v in sisa.items() if v}))
`;
const bersihkan = () => JSON.parse(py(BERSIHKAN));

const SIAPKAN = `
frappe.set_user("Administrator")
from bpt import bengkel
h = bengkel.buat_bengkel(${JSON.stringify(PT)}, "UJ2", ${JSON.stringify(BPT_KODE)}, 3, -6.9, 107.6, "Max", "Bandung", "Jawa Barat")
bengkel.buat_pemilik(h["plant_floor"], ${JSON.stringify(EMAIL)}, "Pemilik Uji", None)
frappe.db.commit()
print(json.dumps(h))
`;

mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true, args: ['--use-angle=metal']});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); }, sids = [];
const JAGA = `(() => { if (window.__dialog) return; window.__dialog = [];
  for (const n of ['msgprint', 'throw']) { const o = frappe[n]; frappe[n] = function (...a) {
    const t = String(a[0]?.message || a[0] || '');
    if (!a[0]?.alert && !/"alert":\\s*1/.test(t)) window.__dialog.push(t);
    return o.apply(this, a); }; } })()`;
const base = `http://${SITE}:${PORT}`;

let page;
try {
  const mode = py('from bpt.replikasi import mode\nprint(mode())');
  if (mode !== 'sumber') { console.log(`bengkel_dua_desk: ${SITE} is mode ${mode}, the Bengkel page needs sumber`); process.exit(1); }
  const sisaAwal = bersihkan();  // a run that died before its cleanup
  check(!Object.keys(sisaAwal).length, 'before the run, left behind: ' + JSON.stringify(sisaAwal));
  const pf = JSON.parse(py(SIAPKAN)).plant_floor;
  check(pf === PT, `the BPT's Plant Floor is ${pf}`);

  const sid = login('Administrator');
  sids.push(sid);
  const ctx = await browser.newContext({viewport: {width: 1440, height: 1000}});
  page = await ctx.newPage();
  page.setDefaultNavigationTimeout(Number(process.env.BENGKEL_NAV_MS) || 60000);
  page.setDefaultTimeout(20000);
  page.errs = [];
  page.on('pageerror', e => page.errs.push('js: ' + e.message));
  page.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource|Unauthorized|403|404/.test(m.text()) && page.errs.push('console: ' + m.text()));
  page.on('response', r => r.status() >= 400 && !/socket\.io|\/icons\/desktop_icons\//.test(r.url()) && page.errs.push(`http ${r.status()} ${r.url()}`));
  await page.goto(`${base}/app?sid=${sid}`);
  await page.goto(base + '/desk/bengkel');
  await page.waitForFunction(() => window.frappe?.csrf_token && window.frappe?.boot, null, {timeout: 60000});
  await page.evaluate(JAGA);

  const dialogs = async siapa => {
    const d = await page.evaluate(() => window.__dialog.splice(0));
    check(!d.length, `${siapa}: a dialog: ${d.join(' | ').slice(0, 200)}`);
    check(!page.errs.length, `${siapa}: ${page.errs.splice(0).join(' | ').slice(0, 1500)}`);
  };
  const akar = '.page-container[data-page-route="bengkel"] .bpt-bengkel';
  const kartu = () => page.locator(akar + ' .kartu', {hasText: PT});
  const modal = teks => page.locator('.modal.show', {hasText: teks});
  const cari = async teks => { await page.fill(akar + ' input.cari', teks); await page.waitForTimeout(300); };
  const tombolKartu = (k, label) => k.locator('button', {hasText: label});
  const tabAktif = () => page.locator(akar + ' .tab-bengkel [aria-selected=true]').getAttribute('data-tab');

  await page.waitForSelector(akar + ' .kartu', {timeout: 30000});
  await cari('UJ2');

  // 1. the BPT's card: Tambah SPBE, no chip
  check(await kartu().count() === 1, 'the BPT tab shows ' + await kartu().count() + ' cards for UJ2');
  let k = kartu().first();
  check(await tombolKartu(k, '+ Tambah SPBE').count() === 1, 'the BPT card has no "+ Tambah SPBE"');
  check(await k.locator('.chip.saudara').count() === 0, 'a one-site PT shows a "juga punya" chip');
  // a one-site PT: its Nonaktifkan stops the owner too (read, then "No")
  await tombolKartu(k, 'Nonaktifkan').click();
  const d1 = modal('Nonaktifkan ' + PT);
  await d1.waitFor();
  const kata1 = await d1.textContent();
  check(/Pemilik, operator dan PC-nya dinonaktifkan/.test(kata1) && !/tetap aktif/.test(kata1), 'the one-site confirm text: ' + kata1.slice(0, 300));
  await d1.locator('button:has-text("No")').click();
  await page.locator('.modal.show').waitFor({state: 'detached', timeout: 15000});
  check(py(`print(frappe.db.get_value("Plant Floor", ${JSON.stringify(PT)}, "bpt_nonaktif"))`) === '0', 'a "No" deactivated the BPT');
  await page.screenshot({path: OUT + 'bengkel_dua_1_kartu.jpg', quality: 70});

  // 2. the dialog, prefilled
  await tombolKartu(k, '+ Tambah SPBE').click();
  const d = modal('Tambah SPBE');
  await d.waitFor();
  check(await d.locator('input[data-fieldname="kode"]').inputValue() === SARAN, 'the kode is not prefilled with ' + SARAN);
  check(await d.locator('input[data-fieldname="koordinat"]').inputValue() === '-6.9, 107.6', 'the coordinates are not the BPT\'s: ' + await d.locator('input[data-fieldname="koordinat"]').inputValue());
  check(await d.locator('input[data-fieldname="kota"]').inputValue() === 'Bandung', 'the kota is not the BPT\'s');
  check(await d.locator('input[data-fieldname="wilayah"]').inputValue() === 'Jawa Barat', 'the wilayah is not the BPT\'s');
  check(/MOR 3/.test(await d.locator('[data-fieldname="mor"]').textContent()), 'the MOR is not MOR 3');
  check(await d.locator('input[data-fieldname="mor"]:not([disabled]):not([readonly])').count() === 0, 'the MOR is editable');
  check(/Max/.test(await d.locator('[data-fieldname="paket"]').textContent()), 'the paket is not Max');
  // a bad kode is refused in the browser before any call
  await d.locator('input[data-fieldname="kode"]').fill('A-B');
  await d.locator('.btn-primary').click();
  await page.waitForFunction(() => /2 sampai 5 huruf besar/.test(document.querySelector('.modal.show .bpt-salah.di-field')?.textContent || ''), null, {timeout: 5000})
    .catch(() => fails.push('a bad kode was not refused in the browser'));
  await page.screenshot({path: OUT + 'bengkel_dua_2_dialog.jpg', quality: 70});
  await d.locator('input[data-fieldname="kode"]').fill(SPBE_KODE.toLowerCase());
  await d.locator('.btn-primary').click();

  // 3. the owner dialog: the PT's owner, ticked
  const dp = modal('Pemilik: ' + PT);
  await dp.waitFor({timeout: 60000});
  check(await dp.locator('input[data-fieldname="akun_lama"]').isChecked(), 'akun_lama is not ticked');
  check(await dp.locator('input[data-fieldname="email"]').inputValue() === EMAIL, 'the owner e-mail is not ' + EMAIL);
  await page.screenshot({path: OUT + 'bengkel_dua_3_pemilik.jpg', quality: 70});
  await dp.locator('.btn-primary').click();
  const dpc = modal('PC SPBE');  // then the first PC step: skipped
  await dpc.waitFor({timeout: 30000});
  await dpc.locator('.btn-modal-secondary, .modal-footer .btn-secondary, button:has-text("Lewati")').first().click();
  await page.locator('.modal.show').waitFor({state: 'detached', timeout: 15000});
  await dialogs('Tambah SPBE');

  // 4. the SPBE tab: the new card with the chip, its owner and its lokasi
  check(await tabAktif() === 'spbe', 'the page did not switch to the SPBE tab');
  k = kartu().first();
  await k.waitFor();
  check(await kartu().count() === 1, 'the SPBE tab shows ' + await kartu().count() + ' cards for UJ2');
  const chip = k.locator('.chip.saudara');
  check(await chip.count() === 1 && (await chip.textContent()).trim() === 'juga punya BPT ' + BPT_KODE, 'the SPBE card chip: ' + await chip.allTextContents());
  const teks = await k.textContent();
  check(teks.includes('kode ' + SPBE_KODE) && teks.includes(EMAIL), 'the SPBE card lacks its kode or the owner: ' + teks.slice(0, 200));
  check(await tombolKartu(k, '+ Tambah BPT').count() === 0, 'the SPBE card of a two-site PT offers + Tambah BPT');
  await page.screenshot({path: OUT + 'bengkel_dua_4_spbe.jpg', quality: 70});

  // 5. the chip: the BPT tab, the sibling found and shown
  await chip.click();
  await page.waitForFunction(() => document.querySelector('.bpt-bengkel .tab-bengkel [aria-selected=true]')?.dataset.tab === 'bengkel');
  check(await page.inputValue(akar + ' input.cari') === `${PT} ${BPT_KODE}`, 'the search box was not filled with the PT and the sibling code');
  k = kartu().first();
  check(await k.getAttribute('data-pf') === PT, 'the found card is not the BPT\'s: ' + await k.getAttribute('data-pf'));
  const chipBpt = k.locator('.chip.saudara');
  check(await kartu().count() === 1 && (await chipBpt.textContent()).trim() === 'juga punya SPBE ' + SPBE_KODE, 'the BPT card chip: ' + await chipBpt.allTextContents());
  check(await tombolKartu(k, '+ Tambah SPBE').count() === 0, 'the BPT card of a two-site PT still offers + Tambah SPBE');

  // 6. the package belongs to the PT: the change asks first, a "No" leaves Max
  await k.locator('select.paket').selectOption('Pro');
  const dk = modal('Paket berlaku untuk BPT dan SPBE PT ini.');
  await dk.waitFor();
  await page.screenshot({path: OUT + 'bengkel_dua_5_paket.jpg', quality: 70});
  await dk.locator('button:has-text("No")').click();
  await page.locator('.modal.show').waitFor({state: 'detached', timeout: 15000});
  await page.waitForTimeout(800);
  check(await kartu().first().locator('select.paket').inputValue() === 'Max', 'the package changed without a yes');
  check(py(`print(frappe.db.get_value("Company", ${JSON.stringify(PT)}, "bpt_paket"))`) === 'Max', 'the stored package changed');

  // 7. Nonaktifkan on the SPBE card: names that site, the owner stays, only that card turns Nonaktif
  await kartu().first().locator('.chip.saudara').click();
  await page.waitForFunction(() => document.querySelector('.bpt-bengkel .tab-bengkel [aria-selected=true]')?.dataset.tab === 'spbe');
  k = kartu().first();
  await tombolKartu(k, 'Nonaktifkan').click();
  const dn = modal('Nonaktifkan ' + LANTAI_SPBE);
  await dn.waitFor();
  const kata = await dn.textContent();
  check(/Hanya operator dan PC lokasi ini/.test(kata) && /Pemilik PT tetap aktif karena PT Uji Dua Lokasi masih aktif/.test(kata), 'the confirm text: ' + kata.slice(0, 300));
  check(!/Pemilik, operator dan PC-nya/.test(kata), 'the confirm still shuts the owner');
  await page.screenshot({path: OUT + 'bengkel_dua_6_nonaktif.jpg', quality: 70});
  await dn.locator('.btn-primary').click();
  await page.locator('.modal.show').waitFor({state: 'detached', timeout: 15000});
  await page.waitForFunction(() => [...document.querySelectorAll('.bpt-bengkel .kartu')].some(c => /UJ2/.test(c.textContent) && c.querySelector('.chip.mati')), null, {timeout: 20000})
    .catch(() => fails.push('the SPBE card did not turn Nonaktif'));
  check(await kartu().first().locator('.chip.mati').count() === 1, 'the SPBE card has no Nonaktif chip');
  const owner = py(`print(frappe.db.get_value("User", ${JSON.stringify(EMAIL)}, "enabled"))`);
  check(owner === '1', 'the PT owner was disabled by the SPBE\'s Nonaktifkan: ' + owner);
  const bpt = py(`print(frappe.db.get_value("Plant Floor", ${JSON.stringify(PT)}, "bpt_nonaktif"))`);
  check(bpt === '0', 'the BPT was marked Nonaktif: ' + bpt);
  await kartu().first().locator('.chip.saudara').click();  // the BPT card: still active
  await page.waitForFunction(() => document.querySelector('.bpt-bengkel .tab-bengkel [aria-selected=true]')?.dataset.tab === 'bengkel');
  check(await kartu().first().locator('.chip.mati').count() === 0, 'the BPT card turned Nonaktif too');
  await dialogs('Nonaktifkan');

  // 8. Aktifkan lagi on the SPBE card
  await kartu().first().locator('.chip.saudara').click();
  await page.waitForFunction(() => document.querySelector('.bpt-bengkel .tab-bengkel [aria-selected=true]')?.dataset.tab === 'spbe');
  await tombolKartu(kartu().first(), 'Aktifkan lagi').click();
  const da = modal('Aktifkan lagi ' + LANTAI_SPBE);
  await da.waitFor();
  const kataA = await da.textContent();
  check(/Pemilik PT tetap aktif\./.test(kataA) && !/ikut aktif kembali/.test(kataA), 'the Aktifkan lagi text: ' + kataA.slice(0, 300));
  await da.locator('.btn-primary').click();
  await page.locator('.modal.show').waitFor({state: 'detached', timeout: 15000});
  await page.waitForFunction(() => [...document.querySelectorAll('.bpt-bengkel .kartu')].some(c => /UJ2/.test(c.textContent) && !c.querySelector('.chip.mati')), null, {timeout: 20000})
    .catch(() => fails.push('the SPBE card stayed Nonaktif after Aktifkan lagi'));
  await dialogs('Aktifkan lagi');
} catch (e) {
  fails.push('exception: ' + (e.stack || e.message).slice(0, 600));
  if (page) await page.screenshot({path: OUT + 'bengkel_dua_gagal.jpg', quality: 70}).catch(() => {});
} finally {
  await browser.close();
  for (const s of sids) py(`frappe.db.delete("Sessions", {"sid": ${JSON.stringify(s)}}); frappe.db.commit()`);
  const sisa = bersihkan();
  if (Object.keys(sisa).length) fails.push('left behind: ' + JSON.stringify(sisa));
  // the change log keeps its rows (see the header): say how many name the PT
  console.log('Log Replikasi rows left naming the PT: ' + py(`print(frappe.db.count("Log Replikasi", {"nama": ("like", ${JSON.stringify(PT + '%')})}))`));
}
if (fails.length) { console.log('bengkel_dua_desk: GAGAL\n- ' + fails.join('\n- ')); process.exit(1); }
console.log('bengkel_dua_desk: lulus');
