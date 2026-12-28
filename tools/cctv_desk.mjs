// CCTV Gate (bpt/cctv.py, page cctv-gate) in real Desk on a mode sumber dev site (env CRAWL_SITE, default
// cloud2.localhost) served on CRAWL_PORT (default 8037, e.g. `bench serve --port 8037`). Needs site config
// `bpt_cctv_url` (a relay address nothing listens on, e.g. http://127.0.0.1:18888) and `bpt_cctv_kamera`
// {"UJBS": ["gate"]}, and an SPBE Plant Floor. Accounts: `bpt.cctv._uji_akun` makes a System Manager and an SPBE User
// (and the gate row UJBS when missing), `_uji_hapus` removes them at the end, also on failure; sign-in is a bench
// session (no OTP, `frappe.flags.bpt_sesi_bench`). As the System Manager: the page lists UJBS, picking it shows
// "Menghubungkan..." then "Kamera tidak terjangkau" with "Coba lagi" (no relay); a failing list (a faked 500) shows the
// error line with "Coba lagi", which loads it again. The PC SPBE (`_uji_pc_desk`, a test Perangkat Lokasi row; online
// for the cases above): offline shows "PC SPBE sedang tidak terhubung. Terakhir terhubung ..." with no connecting and no "Coba
// lagi", and back online the page's 30 s re-check connects by itself; no PC shows "PC SPBE belum terpasang di SPBE ini.".
// As the SPBE User: /desk/cctv-gate is not
// found (sent back to /desk). Fails on any dialog, JS error or HTTP 4xx/5xx. Last line `cctv_desk: lulus`.
//
// `--lokal`: against the local chain of tools/cctv_lokal.sh (`naik` first; relay HLS on 127.0.0.1:18888, which is
// what `bpt_cctv_url` must name). Before the browsers, by curl and ffprobe: the relay refuses the playlist with no
// token, a token for another camera or SPBE, an expired one (1 s, `cctv._tiket_uji`), a valid one in `?jwt=` or
// `?token=`, a valid Bearer on a media playlist without the session, and a live session once its token's `exp` has
// passed; a session's secret on another path gets 401; the PC refuses a read without or with a wrong password.
// Then, in Chromium and WebKit, the viewer's video plays (currentTime grows) and, after the tab closes, the camera
// MediaMTX shows no reader within LEPAS_S; meanwhile, with site config `bpt_cctv_berlaku_uji` 75 (set and removed
// here), playback runs past the first token's exp across the page's player swaps. Last, `cctv_lokal.sh kamera-mati` and the page shows
// "Kamera tidak terjangkau". The camera stays stopped: `cctv_lokal.sh turun`, then `naik`, to run it again.
//
// `--url-saja`: no test; prints `http://<site>:<port>/desk/cctv-gate?sid=...`, the page signed in as the System Manager
// that `_uji_akun` made, to open in your own browser (the real-camera test, .claude/rules/tools.md).
import {chromium, webkit} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync, readFileSync} from 'fs';
import {tmpdir} from 'os';
import {join} from 'path';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', OUT = new URL('out/', import.meta.url).pathname;
const SITE = process.env.CRAWL_SITE || 'cloud2.localhost', PORT = process.env.CRAWL_PORT || '8037';
const py = (site, code) => execFileSync(BENCH + '/env/bin/python', ['-c', `import frappe\nfrappe.init(site=${JSON.stringify(site)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = (site, user) => py(site, `from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True  # the bench's own session: no OTP on the cloud (replikasi/akun.py)
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
const SM = 'cek-cctv-desk-sm@contoh.test', SPBE = 'cek-cctv-desk-spbe@contoh.test';
mkdirSync(OUT, {recursive: true});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); }, sids = [];
let browser;

const JAGA = `(() => { if (window.__dialog) return; window.__dialog = [];
  for (const n of ['msgprint', 'throw']) { const o = frappe[n]; frappe[n] = function (...a) { window.__dialog.push(String(a[0]?.message || a[0] || '')); return o.apply(this, a); }; } })()`;

async function open(user, path, sebelum) {
  const sid = login(SITE, user);
  sids.push(sid);
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}});
  // a second SPBE on the list: one alone is picked by itself (Abel 2026-12-28, satu_desk.mjs), and these cases pick by hand
  await ctx.route(/bpt\.cctv\.daftar/, async r => {
    const res = await r.fetch(), b = await res.json().catch(() => null);
    if (!Array.isArray(b?.message)) return r.fulfill({response: res});
    return r.fulfill({response: res, json: {...b, message: [...b.message, {kode: 'UJX', nama: 'SPBE Kedua', kamera: ['gate'], pc: {status: 'tidak-ada'}}]}});
  });
  const page = await ctx.newPage();
  if (sebelum) await sebelum(page);
  page.errs = [];
  page.on('pageerror', e => page.errs.push('js: ' + (e.message || e.stack || String(e))));
  // the relay is down on purpose: its refused connection is the state under test
  page.on('console', m => m.type() === 'error' && !/socket\.io|Failed to load resource|Unauthorized|ERR_CONNECTION_REFUSED|Viewport argument key "minimal-ui"/.test(m.text()) && page.errs.push('console: ' + m.text()));
  // not this page's: a bench whose apps/frappe is another bench's (its dist hashes differ from this bench's assets.json),
  // and the Asisten's "Halo Perta" list, refused on a site without the voice's key (suara._jaga)
  const LAIN = /socket\.io|\/assets\/(frappe|erpnext)\/dist\/.*\.css$|\/api\/method\/bpt\.halo\.daftar$/;
  page.on('response', r => r.status() >= 400 && !(r.status() < 500 && LAIN.test(r.url())) && !/socket\.io/.test(r.url()) && page.errs.push(`http ${r.status()} ${r.url()}`));
  const base = `http://${SITE}:${PORT}`;
  await page.goto(`${base}/app?sid=${sid}`);
  await page.goto(base + path);
  await page.waitForFunction(() => window.frappe?.csrf_token && window.frappe?.boot, null, {timeout: 30000});
  await page.evaluate(JAGA);
  return page;
}
const tutup = async (page, siapa) => {
  const dialog = await page.evaluate(() => window.__dialog || []);
  check(!dialog.length, `${siapa}: a dialog: ${dialog.join(' | ').slice(0, 200)}`);
  // and one shown before JAGA was installed (the list call can beat it)
  check(!(await page.$('.modal.show')), `${siapa}: a dialog on screen`);
  check(!page.errs.length, `${siapa}: ${page.errs.join(' | ').slice(0, 400)}`);
  await page.context().close();
};

const LOKAL = process.argv.includes('--lokal');
// tab closed -> no reader at the camera: the relay's HLS session lives 30-40 s after the last request (fixed in
// MediaMTX v1.22.1), then 10 s at the relay and 10 s + 10 s at the PC (deploy/live/*.yml.j2): ~65 s measured
const LEPAS_S = Number(process.env.CCTV_LEPAS_S || 75);
const RELAY = 'http://127.0.0.1:18888/spbe/UJBS/gate/', KAMERA_API = 'http://127.0.0.1:19997/v3/paths/get/Streaming/Channels/102';
const BERLAKU_UJI = 75;  // site config bpt_cctv_berlaku_uji for the playback case, removed after it
const tunggu = ms => new Promise(r => setTimeout(r, ms));
const tiket = (spbe, kamera, berlaku) => py(SITE, `from bpt import cctv\nprint(cctv._tiket_uji(${JSON.stringify(SM)}, ${JSON.stringify(spbe)}, ${JSON.stringify(kamera)}, ${berlaku}))`);
// curl as a plain client: the HTTP status, or the body with `isi`
const curl = (url, token, isi) => {
  const a = ['-s', '-L', '--max-time', '20'];
  if (token) a.push('-H', 'Authorization: Bearer ' + token);
  if (!isi) a.push('-o', '/dev/null', '-w', '%{http_code}');
  return execFileSync('curl', [...a, url]).toString();
};
const pembaca = async () => (await (await fetch(KAMERA_API)).json()).readerCount;
const ffprobe = url => {
  try { execFileSync('ffprobe', ['-v', 'error', '-rw_timeout', '15000000', '-rtsp_transport', 'tcp', url], {stdio: 'pipe'}); return 'ok'; }
  catch (e) { return String(e.stderr); }
};

async function lokal() {
  const dir = readFileSync(join(tmpdir(), 'bpt-cctv-lokal.dir'), 'utf8').trim();
  const sandi = readFileSync(join(dir, 'relay_pass'), 'utf8').trim();
  const sah = tiket('UJBS', 'gate', 120);
  check(curl(RELAY + 'index.m3u8', sah) === '200', 'relay: a valid token is not served');
  check(curl(RELAY + 'index.m3u8') === '401', 'relay: no token not refused');
  check(curl(RELAY + 'index.m3u8', tiket('UJBS', 'lain', 120)) === '401', 'relay: a token for another camera not refused');
  check(curl(RELAY + 'index.m3u8', tiket('XXXX', 'gate', 120)) === '401', 'relay: a token for another SPBE not refused');
  const basi = tiket('UJBS', 'gate', 1);
  await tunggu(2500);
  check(curl(RELAY + 'index.m3u8', basi) === '401', 'relay: an expired token not refused');
  check(curl(RELAY + 'index.m3u8?jwt=' + sah) === '401', 'relay: ?jwt= accepted');
  check(curl(RELAY + 'index.m3u8?token=' + sah) === '401', 'relay: ?token= accepted');
  check(curl(RELAY + 'video1_stream.m3u8', sah) === '401', 'relay: a media playlist without a session served');
  // a live session dies at its token's exp: the same media playlist URL is refused right after
  const pendek = tiket('UJBS', 'gate', 8), mulai = Date.now();
  const media = (curl(RELAY + 'index.m3u8', pendek, true).match(/^video1_stream\.m3u8\?session=[0-9a-f-]+$/m) || [])[0];
  check(!!media, 'relay: no media playlist with a session in the multivariant playlist');
  if (media) {
    check(curl(RELAY + media) === '200', 'relay: the session did not serve its media playlist');
    check(curl(RELAY.replace('/gate/', '/lain/') + media) === '401', 'relay: a session on another path not answered 401');
    await tunggu(Math.max(0, 8000 + 2500 - (Date.now() - mulai)));
    check(curl(RELAY + media) === '401', 'relay: the session outlived its token');
  }
  check(/401/.test(ffprobe('rtsp://127.0.0.1:8554/gate')), 'pc: a read without a password not refused');
  check(/401/.test(ffprobe('rtsp://relay:salah@127.0.0.1:8554/gate')), 'pc: a wrong password not refused');
  check(ffprobe(`rtsp://relay:${sandi}@127.0.0.1:8554/gate`) === 'ok', 'pc: the relay user cannot read gate');
  for (let i = 0; i < 60 && await pembaca(); i++) await tunggu(1000);  // the probes' own readers leave first

  // tokens of BERLAKU_UJI s (renewed 60 s before exp): the page must swap in a new HLS session before the first dies
  py(SITE, `from frappe.installer import update_site_config\nupdate_site_config("bpt_cctv_berlaku_uji", ${BERLAKU_UJI})\nprint("ok")`);
  try { for (const [nama, mesin] of [['chromium', chromium], ['webkit', webkit]]) {
    browser = await (nama === 'chromium'
      ? mesin.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true, args: ['--use-angle=metal']})
      : mesin.launch({headless: true}));
    const page = await open(SM, '/desk/cctv-gate');
    // Chromium: the first renewal's warm-up player is refused (a 401 on its playlist): the page must try again
    // after ULANG_S (10 s) with a new token while the old one still plays. Without that retry the next try is the
    // regular renewal (berlaku - 60 s: 15 s here, 540 s with real tokens, past the old token's exp)
    // Every playlist request in the 3 s after the first refusal is refused too (hls.js's own quick retries); the
    // page's retry is the first request let through after them.
    const playlist = {n: 0, ditolak: 0, tolak0: 0, lolos: 0};
    if (nama === 'chromium') await page.route(/:18888\/spbe\/UJBS\/gate\/index\.m3u8/, async r => {
      const kini = Date.now();
      if (++playlist.n === 2 || (playlist.tolak0 && kini - playlist.tolak0 < 3000)) {
        playlist.tolak0 ||= kini;
        playlist.ditolak++;
        return r.fulfill({status: 401, body: '', headers: {'Access-Control-Allow-Origin': `http://${SITE}:${PORT}`}});
      }
      if (playlist.tolak0 && !playlist.lolos) playlist.lolos = kini;
      return r.continue();
    });
    await page.waitForSelector('.bpt-cctv .c-spbe option[value="UJBS"]', {state: 'attached', timeout: 30000});
    await page.selectOption('.bpt-cctv .c-spbe', 'UJBS');
    const t0 = await page.waitForFunction(() => document.querySelector('.bpt-cctv .c-video')?.currentTime > 1, null, {timeout: 40000})
      .then(() => page.evaluate(() => document.querySelector('.bpt-cctv .c-video').currentTime)).catch(() => 0);
    check(t0 > 1, `${nama}: the video never played`);
    await page.evaluate(() => {
      const el = document.querySelector('.bpt-cctv .c-status');
      window.__status = [];
      new MutationObserver(() => window.__status.push(el.textContent)).observe(el, {childList: true, characterData: true, subtree: true});
    });
    // past the first token's exp, across the player swaps: each new HLS session has its own timeline (a swapped-in
    // <video> starts again near 14 s), so the page sums the growth of the shown video's currentTime every 250 ms
    await page.evaluate(() => {
      let el = null, ct = 0;
      window.__main = 0;
      window.__ganti = 0;
      setInterval(() => {
        const v = document.querySelector('.bpt-cctv .c-video');
        if (v === el) window.__main += Math.max(0, v.currentTime - ct);
        else if (el) window.__ganti++;
        el = v;
        ct = v.currentTime;
      }, 250);
    });
    const LAMA_S = BERLAKU_UJI + 30;
    let main = 0, ganti = 0;
    for (let mulai = Date.now(); Date.now() - mulai < LAMA_S * 1000;) {
      await tunggu(5000);
      const [m, g] = await page.evaluate(() => [window.__main, window.__ganti]);
      check(m - main >= 3, `${nama}: playback stalled: ${(m - main).toFixed(1)} s played in 5 s (swaps so far ${g})`);
      [main, ganti] = [m, g];
    }
    const t1 = t0 + main;
    check(main >= LAMA_S - 15, `${nama}: only ${main.toFixed(1)} s played in ${LAMA_S} s`);
    const status = await page.evaluate(() => window.__status);
    check(!status.includes('Kamera tidak terjangkau'), `${nama}: "Kamera tidak terjangkau" during renewals ${JSON.stringify(status)}`);
    check(ganti >= 2, `${nama}: only ${ganti} player swaps in ${LAMA_S} s`);
    check(await page.evaluate(() => document.querySelectorAll('.bpt-cctv .c-video').length) <= 2, `${nama}: old players left in the page`);
    check(!(await page.isVisible('.bpt-cctv .c-status')), `${nama}: a status line while playing`);
    check(await pembaca() >= 1, `${nama}: no reader at the camera while playing`);
    if (nama === 'chromium') {
      const jeda = (playlist.lolos - playlist.tolak0) / 1000;
      check(playlist.ditolak >= 1 && playlist.lolos, `${nama}: the refused warm-up was not retried (playlists ${playlist.n}, refused ${playlist.ditolak})`);
      check(jeda > 8 && jeda < 13, `${nama}: the refused warm-up was retried after ${jeda.toFixed(1)} s, not ULANG_S`);
      page.errs = page.errs.filter(e => !/^http 401 http:\/\/127\.0\.0\.1:18888\/spbe\/UJBS\/gate\/index\.m3u8$/.test(e));  // the forced refusal
    }
    await page.screenshot({path: OUT + `cctv_lokal_${nama}.jpg`, type: 'jpeg', quality: 85});
    await tutup(page, nama);
    const lepas = Date.now();
    let n = 1;
    while ((n = await pembaca()) && Date.now() - lepas < 120000) await tunggu(500);
    const detik = Math.round((Date.now() - lepas) / 100) / 10;
    console.log(`${nama}: played ${(t1 - t0).toFixed(1)} s in ${LAMA_S} s after the first ${t0.toFixed(1)} s, ${ganti} player swaps; camera readers 0 after ${detik} s`);
    check(!n && detik <= LEPAS_S, `${nama}: camera still read ${detik} s after the tab closed (limit ${LEPAS_S} s)`);
    await browser.close();
  } } finally {
    py(SITE, 'from frappe.installer import update_site_config\nupdate_site_config("bpt_cctv_berlaku_uji", "None")\nprint("ok")');
  }

  // the camera goes away: the page says so
  execFileSync(new URL('cctv_lokal.sh', import.meta.url).pathname, ['kamera-mati'], {stdio: 'inherit'});
  browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true, args: ['--use-angle=metal']});
  const page = await open(SM, '/desk/cctv-gate');
  await page.waitForSelector('.bpt-cctv .c-spbe option[value="UJBS"]', {state: 'attached', timeout: 30000});
  await page.selectOption('.bpt-cctv .c-spbe', 'UJBS');
  await page.waitForFunction(() => document.querySelector('.bpt-cctv .c-status')?.textContent === 'Kamera tidak terjangkau', null, {timeout: 40000})
    .catch(() => fails.push('camera down: never "Kamera tidak terjangkau"'));
  check(await page.isVisible('.bpt-cctv .c-ulang'), 'camera down: no "Coba lagi"');
  await page.screenshot({path: OUT + 'cctv_lokal_mati.jpg', type: 'jpeg', quality: 85});
  page.errs = page.errs.filter(e => !/^http \d+ http:\/\/127\.0\.0\.1:18888\//.test(e));  // the relay's own refusals: the case
  await tutup(page, 'camera down');
}

// `--url-saja`: for a person's own browser (the real-camera test, `cctv_lokal.sh naik --kamera-asli`): print the page's
// address signed in as the System Manager that `_uji_akun` made (run it first), then stop. No browser, no cleanup here.
if (process.argv.includes('--url-saja')) {
  console.log(`http://${SITE}:${PORT}/desk/cctv-gate?sid=${login(SITE, SM)}`);
  process.exit(0);
}

try {
  check(py(SITE, 'from bpt import cctv\nprint(cctv._uji_akun())') === 'ok', '_uji_akun failed');
  if (LOKAL) { await lokal(); await browser.close(); }
  browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true, args: ['--use-angle=metal']});

  // a viewer: the list, then the states without a relay (with --lokal: the camera is down by now)
  let page = await open(SM, '/desk/cctv-gate');
  await page.waitForSelector('.bpt-cctv .c-spbe option[value="UJBS"]', {state: 'attached', timeout: 30000});
  check((await page.textContent('.bpt-cctv .c-status')) === 'Pilih SPBE dulu untuk melihat kameranya.', 'viewer: no "Pilih SPBE dulu" before a pick');
  // no black stage and no toolbar until an SPBE is picked (Abel 2026-12-25), both once it is
  const panggung = () => page.evaluate(() => [getComputedStyle(document.querySelector('.bpt-cctv .c-panggung')).backgroundColor !== 'rgba(0, 0, 0, 0)',
    document.querySelector('.bpt-cctv .fio-toolbar').checkVisibility()].join());
  check((await panggung()) === 'false,false', 'viewer: the stage or its toolbar shows before a pick');
  await page.evaluate(() => {
    const el = document.querySelector('.bpt-cctv .c-status');
    window.__status = [];
    new MutationObserver(() => window.__status.push(el.textContent)).observe(el, {childList: true, characterData: true, subtree: true});
  });
  await page.selectOption('.bpt-cctv .c-spbe', 'UJBS');
  check((await panggung()) === 'true,true', 'viewer: no stage or toolbar after a pick');
  await page.waitForFunction(() => document.querySelector('.bpt-cctv .c-status')?.textContent === 'Kamera tidak terjangkau', null, {timeout: 40000})
    .catch(() => fails.push('viewer: never "Kamera tidak terjangkau"'));
  const urutan = await page.evaluate(() => window.__status);
  const i = urutan.indexOf('Menghubungkan...'), j = urutan.indexOf('Kamera tidak terjangkau');
  check(i >= 0 && j > i, `viewer: states ${JSON.stringify(urutan)}`);
  check(await page.isVisible('.bpt-cctv .c-ulang'), 'viewer: no "Coba lagi"');
  await page.screenshot({path: OUT + 'cctv_viewer.jpg', type: 'jpeg', quality: 85});
  if (LOKAL) page.errs = page.errs.filter(e => !/^http \d+ http:\/\/127\.0\.0\.1:18888\//.test(e));  // camera down
  await tutup(page, 'viewer');

  // the PC SPBE offline (last report past perangkat.MENIT_BASI): the notice with its time, no connecting, no "Coba
  // lagi"; back online, the page's 30 s re-check connects by itself
  const pcDesk = keadaan => check(py(SITE, `from bpt import cctv\nprint(cctv._uji_pc_desk(${JSON.stringify(keadaan)}))`) === 'ok', `_uji_pc_desk ${keadaan} failed`);
  pcDesk('offline');
  page = await open(SM, '/desk/cctv-gate');
  await page.waitForSelector('.bpt-cctv .c-spbe option[value="UJBS"]', {state: 'attached', timeout: 30000});
  await page.evaluate(() => {
    const el = document.querySelector('.bpt-cctv .c-status');
    window.__status = [];
    new MutationObserver(() => window.__status.push(el.textContent)).observe(el, {childList: true, characterData: true, subtree: true});
  });
  await page.selectOption('.bpt-cctv .c-spbe', 'UJBS');
  const mati = await page.waitForFunction(() => /^PC SPBE sedang tidak terhubung\. Terakhir terhubung \S.+\.$/.test(document.querySelector('.bpt-cctv .c-status')?.textContent || ''), null, {timeout: 15000})
    .then(() => page.textContent('.bpt-cctv .c-status')).catch(() => null);
  check(!!mati, 'pc offline: no offline notice: ' + JSON.stringify(await page.textContent('.bpt-cctv .c-status')));
  check(!(await page.evaluate(() => window.__status)).includes('Menghubungkan...'), 'pc offline: still tried to connect');
  check(!(await page.isVisible('.bpt-cctv .c-ulang')), 'pc offline: "Coba lagi" shown');
  check(!(await page.isVisible('.bpt-cctv .c-muat')), 'pc offline: the loading mark shown');
  await page.screenshot({path: OUT + 'cctv_pc_offline.jpg', type: 'jpeg', quality: 85});
  pcDesk('online');
  await page.waitForFunction(() => window.__status.includes('Menghubungkan...'), null, {timeout: 45000})
    .catch(() => fails.push('pc back online: the page did not reconnect within 45 s'));
  await page.waitForFunction(() => document.querySelector('.bpt-cctv .c-status')?.textContent === 'Kamera tidak terjangkau', null, {timeout: 40000})
    .catch(() => fails.push('pc back online: never "Kamera tidak terjangkau" (no relay)'));
  if (LOKAL) page.errs = page.errs.filter(e => !/^http \d+ http:\/\/127\.0\.0\.1:18888\//.test(e));
  await tutup(page, 'pc offline');

  // no PC SPBE at the SPBE
  pcDesk('tidak-ada');
  page = await open(SM, '/desk/cctv-gate');
  await page.waitForSelector('.bpt-cctv .c-spbe option[value="UJBS"]', {state: 'attached', timeout: 30000});
  await page.selectOption('.bpt-cctv .c-spbe', 'UJBS');
  await page.waitForFunction(() => document.querySelector('.bpt-cctv .c-status')?.textContent === 'PC SPBE belum terpasang di SPBE ini.', null, {timeout: 15000})
    .catch(() => fails.push('no pc: no "PC SPBE belum terpasang" notice'));
  check(!(await page.isVisible('.bpt-cctv .c-ulang')), 'no pc: "Coba lagi" shown');
  await tutup(page, 'no pc');
  pcDesk('online');

  // the list fails (server answers 500): the error line with "Coba lagi", never "no camera"; the retry loads it
  let gagalDaftar = true;
  page = await open(SM, '/desk/cctv-gate', p => p.route(/bpt\.cctv\.daftar/, r => gagalDaftar ? r.fulfill({status: 500, body: '{}', contentType: 'application/json'}) : r.continue()));
  await page.waitForSelector('.bpt-cctv .c-ulang', {state: 'visible', timeout: 30000}).catch(() => fails.push('list error: no "Coba lagi"'));
  const st = await page.textContent('.bpt-cctv .c-status');
  check(st === 'Kamera tidak terjangkau', 'list error: status ' + JSON.stringify(st));
  gagalDaftar = false;
  await page.click('.bpt-cctv .c-ulang');
  await page.waitForSelector('.bpt-cctv .c-spbe option[value="UJBS"]', {state: 'attached', timeout: 15000}).catch(() => fails.push('list error: the retry did not load the list'));
  // the 500 this case made, and Frappe's error sound on it (play_sound, refused autoplay)
  page.errs = page.errs.filter(e => !/http 500 .*bpt\.cctv\.daftar|play\(\) failed because the user didn't interact/.test(e));
  await tutup(page, 'list error');

  // an SPBE operator: the route is not found (sent home), nothing of the page drawn
  page = await open(SPBE, '/desk/cctv-gate');
  await page.waitForTimeout(3000);
  check(!/cctv-gate/.test(page.url()), 'spbe user: still on ' + page.url());
  check(!(await page.$('.bpt-cctv')), 'spbe user: the page was drawn');
  check(!(await page.evaluate(() => !!frappe.boot.page_info?.['cctv-gate'])), 'spbe user: cctv-gate in page_info');
  await page.screenshot({path: OUT + 'cctv_spbe.jpg', type: 'jpeg', quality: 85});
  await tutup(page, 'spbe user');
} catch (e) { fails.push('crash: ' + (e.stack || e)); }
finally {
  for (const sid of sids) py(SITE, `frappe.db.delete("Sessions", {"sid": ${JSON.stringify(sid)}}); frappe.db.commit()`);
  try { py(SITE, 'from bpt import cctv\nprint(cctv._uji_hapus())'); } catch (e) { fails.push('_uji_hapus: ' + e.message); }
  if (browser) await browser.close();
}
if (fails.length) { console.log(fails.join('\n')); console.log('cctv_desk: GAGAL'); process.exit(1); }
console.log('cctv_desk: lulus');
