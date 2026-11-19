// Every screen each role can reach in real Desk, looking for errors (bench start must be running; read-only: nothing is
// saved, no Asisten question). Each demo user logs in like `bench browse` (a session deleted at the end) and walks every
// item of every sidebar it is given, plus the Desktop, its own user settings, Pencarian and Pemberitahuan. On a list it
// also opens Saved Filters, the filter popover, the report view, the first record (every tab) and, where the user may
// create, the new form (never saved). Reports run with their default filters.
// Recorded: API responses >= 400, error dialogs and alerts (frappe.msgprint/show_alert), uncaught JS errors, console
// errors, a form's and a report's PDF, and the server's tracebacks during the run (bench-start.log, Error Log). Report: out/desk_crawl.json; exit 1
// on any error. `node desk_crawl.mjs [user ...]` crawls only those users.
// Env: BPT_BENCH (the bench, default ~/Desktop/bpt-bench), CRAWL_SITE (default bpt.localhost; a *.localhost site served
// by `bench start` on :8001, e.g. the on-prem copy: `tools/e2e_salinan.sh crawl <folder>` sets it up), CRAWL_RAHASIA_FILE
// (a 0600 JSON file {user: {pw, otp}}: those users sign in for real, password + OTP, then change the temporary
// password, as the copy requires; the others get a session like `bench browse`).
import {chromium} from 'playwright-core';
import {execFileSync} from 'child_process';
import {mkdirSync, writeFileSync, readFileSync, rmSync, statSync} from 'fs';
import crypto from 'node:crypto';

const BENCH = process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench', SITE_NAME = process.env.CRAWL_SITE || 'bpt.localhost',
  SITE = `http://${SITE_NAME}:${process.env.CRAWL_PORT || 8001}`, OUT = new URL('out/', import.meta.url).pathname;
const LOG = BENCH + '/logs/bench-start.log';
const USERS = process.argv.slice(2).length ? process.argv.slice(2) : ['Administrator', 'pertamina@contoh.test', 'mor3@contoh.test',
  'pemilik@sumedang.test', 'operator@sumedang.test', 'pemilik@mebidangro.test', 'operator@mebidangro.test'];
// BPT_DOCKER=1: the local Docker stack (make up, CRAWL_SITE=bpt-docker.localhost CRAWL_PORT=8090): its backend runs the
// Python; no bench log there, so only Error Log rows count on the server's side (`docker compose -p bpt-local logs backend`)
const DOCKER = process.env.BPT_DOCKER;
const [PY, PRE] = DOCKER
  ? ['docker', ['compose', '-p', 'bpt-local', 'exec', '-T', '-w', '/home/frappe/frappe-bench/sites', 'backend', '/home/frappe/frappe-bench/env/bin/python']]
  : [BENCH + '/env/bin/python', []];
const py = code => execFileSync(PY, [...PRE, '-c', `import frappe\nfrappe.init(site=${JSON.stringify(SITE_NAME)}, sites_path=".")\nfrappe.connect()\n${code}`],
  {cwd: DOCKER ? undefined : BENCH + '/sites'}).toString().trim().split('\n').pop();
const login = user => py(`from frappe.auth import CookieManager, LoginManager
frappe.utils.set_request(path="/"); frappe.local.cookie_manager = CookieManager(); frappe.local.login_manager = LoginManager()
frappe.flags.bpt_sesi_bench = True  # the bench's own session: no user needs an OTP for it on a copy or a cloud (replikasi/akun.py)
frappe.local.login_manager.login_as(${JSON.stringify(user)}); frappe.db.commit(); print(frappe.session.sid)`);
const exe = process.env.BPT_CHROME || undefined;  // unset: the Chromium build of the pinned playwright-core
mkdirSync(OUT, {recursive: true});

const start = py('print(frappe.utils.now())'), logFrom = DOCKER ? 0 : statSync(LOG).size;
// BPT_HOST_IP (opt-in): *.localhost resolved to that address (e.g. the LAN IP while another stack holds
// 127.0.0.1:8001), Host headers and cookies stay on the .localhost names
const browser = await chromium.launch({executablePath: exe, headless: true, args: ['--use-angle=metal', '--ignore-gpu-blocklist', '--enable-gpu',
  ...(process.env.BPT_HOST_IP ? ['--host-resolver-rules=MAP *.localhost ' + process.env.BPT_HOST_IP] : [])]});
const found = [], sids = [];
const RAHASIA = process.env.CRAWL_RAHASIA_FILE ? JSON.parse(readFileSync(process.env.CRAWL_RAHASIA_FILE, 'utf8')) : {};
if (process.env.CRAWL_RAHASIA_FILE) rmSync(process.env.CRAWL_RAHASIA_FILE);  // read once; the shell removes it again
const totp = rahasia => {  // RFC 6238, as pyotp: base32 secret, SHA-1, 30 s, 6 digits
  const abc = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  let bit = '';
  for (const c of rahasia.replace(/=+$/, '').toUpperCase()) bit += abc.indexOf(c).toString(2).padStart(5, '0');
  const kunci = Buffer.from(bit.match(/.{8}/g).map(b => parseInt(b, 2)));
  const n = Buffer.alloc(8);
  n.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)));
  const h = crypto.createHmac('sha1', kunci).update(n).digest(), o = h[h.length - 1] & 15;
  return String((h.readUInt32BE(o) & 0x7fffffff) % 1e6).padStart(6, '0');
};
// pyotp verifies the current 30 s window only: a code made in its last seconds can reach the server in the next one
// ("Incorrect Verification code", tools/e2e_salinan.sh check 9 on 2026-11-04), so wait for a fresh window first
const jendelaBaru = async () => {
  const sisa = 30000 - (Date.now() % 30000);
  if (sisa < 3000) await new Promise(r => setTimeout(r, sisa + 200));
};
const plain = s => String(s ?? '').replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 300);

// frappe.msgprint and show_alert are wrapped so every dialog and alert is seen, whether or not it is still open
const PATCH = `(() => { if (window.__crawl) return; window.__crawl = [];
  const wrap = (name, kind) => { const o = frappe[name]; frappe[name] = function (...a) {
    try { const m = a[0], o2 = m && typeof m === 'object' ? m : {};
      window.__crawl.push({kind, text: typeof m === 'string' ? m : (o2.message || o2.title || ''), title: o2.title || '',
        indicator: o2.indicator || (typeof a[1] === 'string' ? a[1] : '')}); } catch (e) {}
    return o.apply(this, a); }; };
  wrap('msgprint', 'dialog'); wrap('show_alert', 'alert'); })()`;

async function open(user) {
  const rahasia = RAHASIA[user];
  const sid = rahasia ? null : login(user);
  if (sid) sids.push(sid);
  const ctx = await browser.newContext({viewport: {width: 1440, height: 900}});
  const page = await ctx.newPage();
  page.user = user; page.screen = 'boot'; page.live = new Set();
  const add = (kind, detail) => found.push({user, screen: page.screen, kind, detail});
  const ours = r => r.url().startsWith(SITE) && !r.url().includes('/socket.io/');
  page.on('request', r => ours(r) && page.live.add(r));
  page.on('requestfinished', r => page.live.delete(r));
  page.on('requestfailed', r => { page.live.delete(r); ours(r) && !/ERR_ABORTED/.test(r.failure()?.errorText) && add('request failed', `${r.method()} ${short(r.url())} ${r.failure()?.errorText}`); });
  page.on('response', async r => {
    if (!ours(r.request())) return;
    if (r.status() < 400) {  // a message riding on a successful call: which call shows the dialog
      if (!r.url().includes('/api/')) return;
      const sm = await r.json().then(j => j._server_messages && JSON.parse(j._server_messages)).catch(() => null);
      for (const m of sm || []) add('server message', `${r.request().method()} ${short(r.url())} ${plain(JSON.parse(m).message)}`);
      return;
    }
    let why = '';
    try { const j = await r.json(); why = j.exc_type || ''; const sm = j._server_messages && JSON.parse(j._server_messages);
      if (sm?.length) why += ' ' + plain(JSON.parse(sm[0]).message); } catch (e) {}
    add('http ' + r.status(), `${r.request().method()} ${short(r.url())} ${why}`.trim());
  });
  page.on('pageerror', e => add('js error', plain(e.message)));
  // a server traceback printed to the console is the same failure as its http finding
  page.on('console', m => m.type() === 'error' && !/socket\.io|websocket|Failed to load resource|^Traceback/i.test(m.text()) && add('console error', plain(m.text())));
  if (rahasia) {  // a real sign-in: password, OTP, then the temporary password changed (the gate allows nothing else)
    await page.goto(`${SITE}/login`);
    const post = (path, data) => page.evaluate(async ([path, data]) => {
      const r = await fetch(path, {method: 'POST', body: new URLSearchParams(data), headers: {Accept: 'application/json',
        'X-Frappe-CSRF-Token': window.frappe?.csrf_token || ''}});
      return {status: r.status, body: await r.json().catch(() => ({}))};
    }, [path, data]);
    let r = await post('/api/method/login', {usr: user, pwd: rahasia.pw});
    if (r.status === 200 && r.body.tmp_id) {
      await jendelaBaru();
      r = await post('/api/method/login', {otp: totp(rahasia.otp), tmp_id: r.body.tmp_id});
    }
    if (r.status !== 200) throw new Error(`sign-in of ${user} failed: ${r.status}`);
    await page.goto(`${SITE}/desk`);
    await page.waitForFunction(() => window.frappe?.csrf_token && window.frappe.boot, null, {timeout: 60000});
    r = await post('/api/method/bpt.replikasi.akun.ganti_sandi', {pwd_lama: rahasia.pw, pwd_baru: 'Cr-' + crypto.randomBytes(9).toString('base64url') + '9!'});
    if (r.status !== 200) throw new Error(`ganti_sandi of ${user} failed: ${r.status}`);
    for (let i = found.length - 1; i >= 0; i--) if (found[i].user === user && found[i].screen === 'boot') found.splice(i, 1);
  } else await page.goto(`${SITE}/app?sid=${sid}`);
  await page.goto(`${SITE}/desk`);
  await page.waitForFunction(() => window.frappe?.boot?.user && frappe.router, null, {timeout: 60000});
  await settle(page);
  return page;
}
const short = u => decodeURIComponent(u.replace(SITE, '')).replace(/&_=\d+/, '').slice(0, 260);

// quiet = no request of ours in flight for 500 ms; then collect the dialogs and alerts, and close what's open
async function settle(page, max = 30000) {
  const t0 = Date.now();
  let quiet = Date.now();
  while (Date.now() - t0 < max) {
    await page.waitForTimeout(100);
    if (page.live.size) quiet = Date.now();
    else if (Date.now() - quiet > 500) break;
  }
  if (page.live.size) found.push({user: page.user, screen: page.screen, kind: 'slow', detail: [...page.live].map(r => short(r.url())).join(' | ')});
  const msgs = await page.evaluate(PATCH + ';const m = window.__crawl.splice(0); try { frappe.msg_dialog?.hide(); cur_dialog?.hide(); } catch (e) {} ; m').catch(() => []);
  for (const m of msgs) if (plain(m.text)) found.push({user: page.user, screen: page.screen, kind: m.kind + (m.indicator ? ' ' + m.indicator : ''), detail: plain((m.title ? m.title + ': ' : '') + m.text)});
}
async function go(page, path, screen) {
  page.screen = screen;
  await page.evaluate(p => frappe.router.push_state(p.split('?')[0], p.includes('?') ? '?' + p.split('?')[1] : ''), path).catch(e => found.push({user: page.user, screen, kind: 'js error', detail: plain(e.message)}));
  await settle(page);
}
// a PDF the way Desk asks for it; anything but a PDF back is a finding (an error status is already one)
async function pdf(page, url, body) {
  const r = await page.evaluate(async ([url, body]) => { try {
    const r = await fetch(url, body ? {method: 'POST', body: new URLSearchParams(body), headers: {'X-Frappe-CSRF-Token': frappe.csrf_token}} : {});
    const b = new Uint8Array(await r.arrayBuffer());
    return {status: r.status, type: r.headers.get('content-type'), size: b.length, head: String.fromCharCode(...b.slice(0, 5))};
  } catch (e) { return {status: 0}; } }, [url, body]);  // a dropped connection is already a 'request failed' finding
  if (r.status && r.status < 400 && (r.head !== '%PDF-' || r.size < 1000))
    found.push({user: page.user, screen: page.screen, kind: 'bad pdf', detail: `${short(url)} ${r.type} ${r.size} bytes`});
}
const clickText = (page, re) => page.evaluate(src => {
  const re = new RegExp(src, 'i'), el = [...document.querySelectorAll('.page-container:not([style*="none"]) button, .page-container:not([style*="none"]) .btn')]
    .find(b => b.offsetParent && re.test(b.textContent.trim()));
  el?.click();
  return !!el;
}, re.source);

// every Link item of every sidebar this user is given, as the sidebar itself routes it (sidebar_item.js get_path)
const targets = page => page.evaluate(() => {
  const out = new Map();
  for (const [sb, d] of Object.entries(frappe.boot.workspace_sidebar_item || {})) for (const it of d.items || []) {
    if (it.type !== 'Link' || !it.link_to || it.link_type === 'URL') continue;
    let path;
    try {
      if (it.link_type === 'Workspace') path = it.route || '/desk/' + frappe.router.slug(it.link_to);
      else if (it.link_type === 'Report') {
        if (!it.report) continue;
        path = frappe.utils.generate_route({type: 'Report', name: it.link_to, report_ref_doctype: it.report.ref_doctype,
          is_query_report: ['Query Report', 'Script Report'].includes(it.report.report_type)});
      } else {
        const args = {type: it.link_type, name: it.link_to, tab: it.tab};
        if (it.filters && it.link_type === 'DocType') { args.doc_view = 'List'; args.route_options = JSON.parse(frappe.utils.get_filter_as_json(JSON.parse(it.filters))); }
        if (it.link_type === 'Page' && it.route_options) args.route_options = JSON.parse(it.route_options);
        path = frappe.utils.generate_route(args);
      }
    } catch (e) { continue; }
    if (path && !out.has(path)) out.set(path, {path, label: `${sb} › ${it.label || it.link_to}`, type: it.link_type, name: it.link_to});
  }
  return [...out.values()];
});

async function crawl(user) {
  const page = await open(user);
  const list = await targets(page);
  found.push({user, screen: 'boot', kind: 'info', detail: `${list.length} sidebar targets: ${list.map(t => t.label).join(', ')}`});
  await page.evaluate(PATCH);
  await go(page, `/desk/user/${encodeURIComponent(user)}`, 'Pengaturan Saya');
  page.screen = 'Pencarian';
  await page.keyboard.press('Meta+k'); await settle(page);
  await page.keyboard.type('SMD', {delay: 60}); await settle(page);
  await page.keyboard.press('Escape');
  page.screen = 'Pemberitahuan';
  await page.evaluate(() => [...document.querySelectorAll('a, button, .sidebar-item-container, .standard-sidebar-item')].find(e => e.offsetParent && /^Pemberitahuan$/.test(e.textContent.trim()))?.click());
  await settle(page);
  await page.keyboard.press('Escape');
  await go(page, '/desk', 'Desktop');
  for (const t of list) {
    await go(page, t.path, t.label);
    if (t.type === 'Report' && t.path.includes('/query-report/')) {
      page.screen = t.label + ' › PDF';
      await pdf(page, '/api/method/frappe.utils.print_format.report_to_pdf', {html: `<h1>${t.name}</h1><table><tr><td>1</td></tr></table>`});
    }
    if (t.type !== 'DocType') continue;
    const view = await page.evaluate(() => ({list: !!(window.cur_list && cur_list.doctype && location.pathname.includes(frappe.router.slug(cur_list.doctype))),
      first: window.cur_list?.data?.[0]?.name, create: window.cur_list && frappe.model.can_create(cur_list.doctype), tree: !!window.cur_tree}));
    if (!view.list) continue;
    const base = t.path.split('?')[0].replace(/\/view\/.*$/, '');
    page.screen = t.label + ' › Saved Filters';
    if (await clickText(page, /^(Saved Filters|Filter Tersimpan)/)) { await settle(page); await page.keyboard.press('Escape'); }
    page.screen = t.label + ' › Filter';
    if (await clickText(page, /^Filter$/)) { await settle(page); await page.keyboard.press('Escape'); }
    await go(page, base + '/view/report', t.label + ' › Report view');
    if (view.first) {
      await go(page, `${base}/${encodeURIComponent(view.first)}`, `${t.label} › ${view.first}`);
      const tabs = await page.evaluate(() => [...document.querySelectorAll('.form-tabs-list .nav-link')].filter(a => a.offsetParent).map(a => a.textContent.trim()));
      // Desk shows Print on a cancelled record only with Print Settings' allow_print_for_cancelled (form_sidebar.js;
      // download_pdf refuses it with a 403): e2e_salinan.sh's check 2 leaves a cancelled DO first in the cloud's list
      if (await page.evaluate(() => window.cur_frm && frappe.model.can_print(cur_frm.doctype) && (cur_frm.doc.docstatus !== 2
        || cint(frappe.model.get_doc(':Print Settings', 'Print Settings')?.allow_print_for_cancelled)))) {
        page.screen = `${t.label} › ${view.first} › PDF`;
        await pdf(page, `/api/method/frappe.utils.print_format.download_pdf?${new URLSearchParams({doctype: await page.evaluate(() => cur_frm.doctype),
          name: view.first, format: 'Standard', no_letterhead: 1, pdf_generator: 'chrome'})}`);
      }
      for (const [i, tab] of tabs.entries()) {
        page.screen = `${t.label} › ${view.first} › tab ${tab}`;
        await page.evaluate(i => [...document.querySelectorAll('.form-tabs-list .nav-link')].filter(a => a.offsetParent)[i]?.click(), i);
        await settle(page);
      }
    }
    if (view.create) await go(page, base + '/new', t.label + ' › new (not saved)');
  }
  await page.context().close();
}

const cleanup = () => sids.length && py(`from frappe.sessions import delete_session\nfor sid in ${JSON.stringify(sids.splice(0))}:\n    delete_session(sid, reason="desk_crawl.mjs")\nfrappe.db.commit(); print("ok")`);
for (const sig of ['SIGINT', 'SIGTERM']) process.on(sig, () => { cleanup(); process.exit(130); });
try {
  const queue = [...USERS];  // three users at a time
  await Promise.all([0, 1, 2].map(async () => { for (let u; (u = queue.shift());) {
    console.log('crawling', u);
    await crawl(u).catch(e => found.push({user: u, screen: 'crawler', kind: 'crawler error', detail: plain(e.message)}));
  } }));
} finally {
  await browser.close();
  cleanup();
}

// the server's side: tracebacks in the bench log and new Error Log rows during the run
// logFrom is a byte offset (statSync), so cut the bytes before decoding: a string slice moves by one per multi-byte
// character before it and can skip the run's first tracebacks
const log = DOCKER ? [] : readFileSync(LOG).subarray(logFrom).toString('utf8').split('\n');
for (const [i, l] of log.entries()) if (/Traceback/.test(l)) {
  const end = (log.slice(i + 1, i + 80).find(x => /\|\s*(\w+\.)*\w*(Error|Exception)\b/.test(x)) || l).replace(/^.*?\|\s*/, '');
  if (!/^frappe\.exceptions\.PermissionError/.test(end)) found.push({user: '-', screen: 'server log', kind: 'traceback', detail: plain(end)});  // 403s: already an http finding
}
// a .py file saved during the run restarts the dev server and drops what's in flight: findings near it may be that
for (const l of log) if (/Detected change in/.test(l)) found.push({user: '-', screen: 'server log', kind: 'server restarted mid-run', detail: plain(l.replace(/^.*?\|\s*/, ''))});
for (const e of JSON.parse(py(`import json; print(json.dumps(frappe.get_all("Error Log", filters={"creation": [">=", ${JSON.stringify(start)}]}, fields=["method", "error"])))`)))
  found.push({user: '-', screen: 'Error Log', kind: 'error log', detail: plain(`${e.method}: ${e.error.trim().split('\n').pop()}`)});

const errors = found.filter(f => !['info', 'alert', 'alert green', 'alert blue'].includes(f.kind));
writeFileSync(OUT + 'desk_crawl.json', JSON.stringify(found, null, 1));
const groups = new Map();
for (const f of errors) { const k = f.kind + ' | ' + f.detail.replace(/\d{6,}/g, '#'); const g = groups.get(k) || {n: 0, users: new Set(), screens: new Set()}; g.n++; g.users.add(f.user); g.screens.add(f.screen); groups.set(k, g); }
for (const [k, g] of [...groups].sort((a, b) => b[1].n - a[1].n))
  console.log(`\n${g.n}× ${k}\n   users: ${[...g.users].join(', ')}\n   screens: ${[...g.screens].slice(0, 6).join('; ')}${g.screens.size > 6 ? ` (+${g.screens.size - 6})` : ''}`);
console.log(`\n${errors.length} findings in ${groups.size} groups; ${found.filter(f => f.kind === 'info').map(f => f.user + ': ' + f.detail.split(':')[0]).join('; ')}. Full list: out/desk_crawl.json`);
process.exit(errors.length ? 1 : 0);
