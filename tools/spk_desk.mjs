// Surat Perintah Kerja (bpt/spk.py) in real Desk on bpt.localhost:8001, mode tunggal (bench start running, after
// migrate and seed_demo). Each user logs in like `bench browse` (a session made with LoginManager.login_as, deleted at
// the end). A MOR 1 SPK (PT Mebidangro Gas) is made first through bench, then:
//   1. pertamina@contoh.test fills a new SPK for PT Sumedang Indah (MOR 3) and uploads its PDF through the form's
//      Attach button; the upload saves it, private, with its SHA-256 in `sidik`;
//   2. mor3@contoh.test lists only MOR 3's SPKs: that one, never the MOR 1 one;
//   3. pemilik@sumedang.test (pemilik.smd) lists and opens its own SPK and downloads its PDF; the MOR 1 SPK's PDF answers 403,
//      also after an upload_file with its bare file_url (refused), and the File list shows its own SPK's file only;
//   4. operator@sumedang.test has no SPK screen: no sidebar item, no read in boot, the list API refused, no SPK count in
//      the Alokasi form's get_open_count;
// and no error dialog or console error anywhere. Every SPK it made (nomor UJI-SPK-DESK…) is deleted at the end with its PDF.
// Env: BPT_BENCH (default ~/Desktop/bpt-bench), BPT_CHROME (a Chrome/Chromium executable), BPT_HOST_IP (map
// bpt.localhost to this address in Chromium, for a bench on another host).
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync} from 'fs';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', SITE_NAME = 'bpt.localhost';
const SITE = `http://${SITE_NAME}:8001`, OUT = new URL('out/', import.meta.url).pathname;
const DT = 'Surat Perintah Kerja', ROUTE = 'surat-perintah-kerja', NOMOR = 'UJI-SPK-DESK';
const PERTAMINA = 'pertamina@contoh.test', MOR3 = 'mor3@contoh.test', PEMILIK = 'pemilik@sumedang.test', OPERATOR = 'operator@sumedang.test';
const py = code => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(SITE_NAME)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = user => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
const exe = process.env.BPT_CHROME || undefined;  // unset: the Chromium build of the pinned playwright-core
const args = ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu'];
if (process.env.BPT_HOST_IP) args.push(`--host-resolver-rules=MAP ${SITE_NAME} ${process.env.BPT_HOST_IP}`);
mkdirSync(OUT, {recursive: true});

// the MOR 1 SPK, and the PDF the browser uploads (bpt.spk.pdf_contoh: Frappe parses an uploaded .pdf and refuses a broken one)
const awal = JSON.parse(py(`import base64, json
from bpt import setup, spk
frappe.set_user("Administrator")
al = lambda pf: frappe.db.get_value("Alokasi Tabung", {"plant_floor": pf}, "name")
smd, mbd = setup.SITUS[0]["pf"], setup.SITUS[1]["pf"]
assert al(smd) and al(mbd), "no Alokasi row for SMD or MBD: run bpt.setup.seed_demo first"
f = frappe.get_doc({"doctype": "File", "file_name": "uji-spk-mbd.pdf", "content": spk.pdf_contoh("spk_desk mbd " + frappe.generate_hash()), "is_private": 1}).insert()
d = frappe.get_doc({"doctype": spk.DT, "alokasi": al(mbd), "nomor": "${NOMOR}-MBD", "tanggal": "2026-11-01", "berlaku_dari": "2026-11-01", "berlaku_sampai": "2027-10-31", "berkas": f.file_url}).insert()
frappe.db.commit()
print(json.dumps({"mbd": d.name, "mbd_berkas": d.berkas, "al_smd": al(smd), "pdf": base64.b64encode(spk.pdf_contoh("spk_desk " + frappe.generate_hash())).decode()}))`));

const browser = await chromium.launch({executablePath: exe, headless: true, args});
const fails = [], sids = [], check = (ok, what) => { if (!ok) fails.push(what); };
// frappe.msgprint is wrapped after every full load: every dialog is seen, whether or not it is still open; a toast
// (alert, e.g. savedocs' green "Disimpan", which arrives nested in `message`) is not a dialog
const PATCH = `(() => { if (window.__dialog) return; window.__dialog = []; const m = frappe.msgprint;
  const toast = v => { try { v = typeof v === 'string' ? JSON.parse(v) : v; } catch (e) { return false; } if (Array.isArray(v)) return v.length > 0 && v.every(toast); return !!v?.alert || (v?.message !== undefined && v.message !== v && toast(v.message)); };
  frappe.msgprint = function (x, ...a) { if (!toast(x)) __dialog.push(String(x?.message || x).replace(/<[^>]*>/g, ' ').slice(0, 160)); return m.call(this, x, ...a); }; })()`;

async function masuk(user) {
  const sid = login(user);
  sids.push(sid);
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}});
  const page = await ctx.newPage();
  page.errs = [];
  page.on('pageerror', e => page.errs.push(e.message));
  page.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource|Unauthorized/.test(m.text()) && page.errs.push(m.text()));
  page.on('response', r => r.status() >= 400 && r.url().startsWith(SITE) && page.errs.push(`${r.status()} ${r.url().slice(SITE.length, SITE.length + 120)}`));
  await page.goto(`${SITE}/app?sid=${sid}`);
  return {ctx, page};
}
async function buka(page, path) {
  await page.goto(SITE + path);
  await page.waitForFunction(() => window.frappe?.boot && frappe.get_route, null, {timeout: 30000});
  await page.evaluate(PATCH);
}
// rows loaded, or the visible "no result": the empty result element exists while the list still says "Refreshing..."
const daftar = page => page.waitForFunction(dt => window.cur_list?.doctype === dt && Array.isArray(cur_list.data)
  && (cur_list.data.length || document.querySelector('.frappe-list .no-result')?.offsetParent) && cur_list.data, DT, {timeout: 30000}).then(h => h.jsonValue()).catch(() => null);
async function selesai(page, user) {
  const d = await page.evaluate(() => window.__dialog || []);
  check(!d.length, `${user}: no dialog: ${d.join(' | ')}`);
  check(!page.errs.length, `${user}: no console error or 4xx/5xx: ${page.errs.join(' | ').slice(0, 300)}`);
}

let smd = null;
try {
  // 1. Pertamina uploads a PDF SPK from the form
  {
    const {page} = await masuk(PERTAMINA);
    await buka(page, `/desk/${ROUTE}/new`);
    await page.waitForFunction(dt => window.cur_frm?.doctype === dt && cur_frm.is_new(), DT, {timeout: 30000});
    await page.evaluate(PATCH);
    await page.evaluate(([al, nomor]) => cur_frm.set_value({alokasi: al, nomor, tanggal: '2026-11-15', berlaku_dari: '2026-11-15',
      berlaku_sampai: '2027-11-14', keterangan: 'Uji Playwright'}), [awal.al_smd, `${NOMOR}-SMD`]);
    const mor = await page.waitForFunction(() => cur_frm.doc.mor, null, {timeout: 15000}).then(h => h.jsonValue()).catch(() => '');
    check(mor === 'MOR 3', `the BPT's MOR was fetched: ${mor}`);
    await page.locator('.frappe-control[data-fieldname="berkas"] .btn-attach').click();
    await page.locator('.modal.show input[type="file"]').setInputFiles({name: 'spk-uji.pdf', mimeType: 'application/pdf', buffer: Buffer.from(awal.pdf, 'base64')});
    const publik = await page.locator('.modal.show').getByText(/public|publik/i).count();
    check(!publik, 'the uploader offers no public toggle');
    await page.locator('.modal.show .modal-footer .btn-primary').click();
    smd = await page.waitForFunction(() => !cur_frm.is_new() && (cur_frm.doc.berkas || '').startsWith('/private/files/') && !cur_frm.is_dirty()
      && {name: cur_frm.doc.name, berkas: cur_frm.doc.berkas, sidik: cur_frm.doc.sidik}, null, {timeout: 30000}).then(h => h.jsonValue()).catch(() => null);
    check(smd && /^SPK-\d{4}-\d{5,}$/.test(smd.name) && /^[0-9a-f]{64}$/.test(smd.sidik || ''), `the SPK was saved with its private PDF: ${JSON.stringify(smd)}`);
    check(await page.evaluate(() => cur_frm.get_field('berkas').df.read_only || cur_frm.get_field('berkas').disp_status !== 'Write'),
      'the PDF is read only after the first save');
    await page.screenshot({path: OUT + 'spk_pertamina.jpg', type: 'jpeg', quality: 85});
    await selesai(page, PERTAMINA);
  }
  if (!smd) throw new Error('no SPK from the form; the rest needs it');

  // 2. mor3 lists MOR 3's SPKs only
  {
    const {page} = await masuk(MOR3);
    await buka(page, `/desk/${ROUTE}`);
    const rows = await daftar(page) || [];
    const nama = rows.map(r => r.name);
    check(nama.includes(smd.name), `mor3 lists the MOR 3 SPK: ${nama}`);
    check(!nama.includes(awal.mbd), `mor3 does not list the MOR 1 SPK: ${nama}`);
    check(rows.every(r => !r.mor || r.mor === 'MOR 3'), `mor3 lists MOR 3 only: ${rows.map(r => r.mor)}`);
    await page.screenshot({path: OUT + 'spk_mor3.jpg', type: 'jpeg', quality: 85});
    await selesai(page, MOR3);
  }

  // 3. the owner lists, opens and downloads its own; another BPT's PDF is refused
  {
    const {ctx, page} = await masuk(PEMILIK);
    await buka(page, `/desk/${ROUTE}`);
    const nama = (await daftar(page) || []).map(r => r.name);
    check(nama.includes(smd.name) && !nama.includes(awal.mbd), `pemilik.smd lists its own SPK only: ${nama}`);
    await buka(page, `/desk/${ROUTE}/${smd.name}`);
    const terbuka = await page.waitForFunction(n => window.cur_frm?.docname === n && cur_frm.doc.berkas, smd.name, {timeout: 30000}).then(() => true).catch(() => false);
    check(terbuka, 'pemilik.smd opens its SPK');
    check(await page.evaluate(() => !cur_frm.perm?.[0]?.write), 'pemilik.smd reads it only');
    const sendiri = await ctx.request.get(SITE + smd.berkas);
    const isi = await sendiri.body();
    check(sendiri.status() === 200 && isi.subarray(0, 5).toString() === '%PDF-', `pemilik.smd downloads its PDF: ${sendiri.status()}`);
    const lain = await ctx.request.get(SITE + awal.mbd_berkas);
    check(lain.status() === 403, `pemilik.smd gets 403 on the MOR 1 SPK's PDF: ${lain.status()}`);
    // leak hunt 2026-11-15: upload_file with a bare file_url gave the caller a File row it owns on the MOR 1 PDF
    const csrf = await page.evaluate(() => frappe.csrf_token);
    const curi = await ctx.request.post(`${SITE}/api/method/upload_file`, {headers: {'X-Frappe-CSRF-Token': csrf},
      multipart: {file_url: awal.mbd_berkas, is_private: '1'}});
    check(curi.status() !== 200, `upload_file with another BPT's file_url is refused: ${curi.status()}`);
    const lagi = await ctx.request.get(SITE + awal.mbd_berkas);
    check(lagi.status() === 403, `still 403 on the MOR 1 SPK's PDF after upload_file: ${lagi.status()}`);
    const berkas = await ctx.request.get(`${SITE}/api/method/frappe.client.get_list?doctype=File&fields=${encodeURIComponent('["file_url"]')}`
      + `&filters=${encodeURIComponent(JSON.stringify({attached_to_doctype: DT}))}&limit_page_length=0`);
    const url = ((await berkas.json()).message || []).map(r => r.file_url);
    check(berkas.status() === 200 && url.includes(smd.berkas) && !url.includes(awal.mbd_berkas),
      `pemilik.smd lists its own SPK's File only: ${berkas.status()} ${url}`);
    await page.screenshot({path: OUT + 'spk_pemilik.jpg', type: 'jpeg', quality: 85});
    await selesai(page, PEMILIK);
  }

  // 4. the operator has no SPK screen (never routed there: Frappe would answer its own refusal dialog)
  {
    const {ctx, page} = await masuk(OPERATOR);
    await buka(page, '/desk');
    const boot = await page.evaluate(dt => ({
      baca: (frappe.boot.user.can_read || []).includes(dt),
      sidebar: Object.values(frappe.boot.workspace_sidebar_item || {}).some(s => (s.items || []).some(i => i.link_to === dt)),
    }), DT);
    check(!boot.baca && !boot.sidebar, `operator.smd has no SPK screen: ${JSON.stringify(boot)}`);
    const api = await ctx.request.get(`${SITE}/api/method/frappe.client.get_list?doctype=${encodeURIComponent(DT)}`);
    check(api.status() === 403, `operator.smd's SPK list API is refused: ${api.status()}`);
    const berkas = await ctx.request.get(SITE + smd.berkas);
    check(berkas.status() === 403, `operator.smd gets 403 on its BPT's SPK PDF: ${berkas.status()}`);
    // the Alokasi form's connections count: no SPK count for a role that may not read SPKs, even when asked for
    const hitung = await ctx.request.get(`${SITE}/api/method/frappe.desk.notifications.get_open_count?doctype=${encodeURIComponent('Alokasi Tabung')}`
      + `&name=${encodeURIComponent(awal.al_smd)}&items=${encodeURIComponent(JSON.stringify([DT]))}`);
    const isiHitung = JSON.stringify((await hitung.json().catch(() => ({}))).message || {});
    check(hitung.status() === 200 && !isiHitung.includes(DT), `operator.smd gets no SPK count: ${hitung.status()} ${isiHitung.slice(0, 200)}`);
    await selesai(page, OPERATOR);
  }
} finally {
  await browser.close();
  py(`from frappe.sessions import delete_session
frappe.set_user("Administrator")
for n in frappe.get_all("${DT}", filters={"nomor": ("like", "${NOMOR}%")}, pluck="name"):
    frappe.delete_doc("${DT}", n, force=True)
for f in frappe.get_all("File", filters={"file_name": ("like", "spk-uji%")}, pluck="name") + frappe.get_all("File", filters={"file_name": ("like", "uji-spk-mbd%")}, pluck="name"):
    frappe.delete_doc("File", f, force=True, ignore_permissions=True)
for s in ${JSON.stringify(sids)}:
    delete_session(s, reason="spk_desk.mjs")
frappe.db.commit(); print("ok")`);
}
console.log(fails.length ? 'FAIL\n- ' + fails.join('\n- ') : 'spk_desk ok');
process.exitCode = fails.length ? 1 : 0;
