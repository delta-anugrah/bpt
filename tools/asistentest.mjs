// Test the bundled Asisten PERTA PAS panel outside Frappe: role gate, CSS isolation, key isolation, chat history,
// progress, errors, the Gemini Live voice session (SDK and microphone faked), BPT Live placement, phone width.
// No server or API call.
// Tests the last `bench build --app bpt` (bpt/public/dist); screenshots land in out/.
import {chromium} from 'playwright-core';
import {mkdirSync, readdirSync, statSync} from 'fs';

const APP = new URL('../bpt/public/', import.meta.url).pathname, OUT = new URL('out/', import.meta.url).pathname;
const BUNDLE = readdirSync(APP + 'dist/js').filter(f => /^asisten\.bundle\.[^.]+\.js$/.test(f)).map(f => APP + 'dist/js/' + f)
  .sort((a, b) => statSync(b).mtimeMs - statSync(a).mtimeMs)[0];
// The vendored modules (bpt/public/vendor), faked: the Gemini SDK hands the test its callbacks and records what the panel
// sends (window.LIVE). The orb is bundled (asisten/orb.js); its state is on .orb>div's data-state.
const GENAI = `export class GoogleGenAI {
  constructor(o) { (window.LIVE ||= {}).opsi = o; }
  get live() { return {connect: async (a) => {
    Object.assign(window.LIVE, {model: a.model, config: a.config, cb: a.callbacks, sent: [], tools: [], closed: 0});
    return {sendRealtimeInput: (x) => LIVE.sent.push(x), sendClientContent: (x) => LIVE.sent.push({isi: x}), sendToolResponse: (x) => LIVE.tools.push(...x.functionResponses), close: () => LIVE.closed++};
  }}; }
}`;
const serve = route => {
  const url = new URL(route.request().url()), f = url.pathname.slice(1);
  if (f === 'assets/bpt/vendor/genai.js') return route.fulfill({body: GENAI, contentType: 'text/javascript'});
  if (/^assets\/bpt\/audio\/suara\/[\w-]+\.mp3$/.test(f)) return route.fulfill({path: APP + f.slice('assets/bpt/'.length)});
  return f === 'index.html' ? route.fulfill({path: new URL('asistentest.html', import.meta.url).pathname})
    : f === 'asisten.bundle.js' ? route.fulfill({path: BUNDLE}) : route.fulfill({status: 404});
};
const exe = process.env.BPT_CHROME || undefined;  // unset: the Chromium build of the pinned playwright-core
mkdirSync(OUT, {recursive: true});
// a fake microphone (Chromium's beep), granted without a prompt; audio may play without a gesture
const browser = await chromium.launch({executablePath: exe, headless: true,
  args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required']});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); };

async function open(query = '', viewport = {width: 1440, height: 860}, origin = 'https://asisten.test') {
  const page = await browser.newPage({viewport, permissions: origin.startsWith('https') ? ['microphone'] : []});
  const errs = []; page.on('pageerror', e => errs.push(e.message)); page.on('console', m => m.type() === 'error' && !m.text().startsWith('Failed to load resource') && errs.push(m.text()));
  await page.route(origin + '/**', serve);
  await page.goto(`${origin}/index.html${query}`);
  page.errs = errs;
  return page;
}
// wait until the n-th call was answered: the round button is enabled again
const idle = (page, n = 1) => page.waitForFunction(n => LOG.calls.length >= n && !document.getElementById('bpt-asisten').shadowRoot.getElementById('go').disabled, n, {timeout: 5000});
const S = (page, js) => page.evaluate(`(() => { const r = document.getElementById('bpt-asisten')?.shadowRoot; ${js} })()`);

try {
  // role gate
  let page = await open('?role=none');
  check(await page.evaluate(() => !document.getElementById('bpt-asisten')), 'no Asisten topic -> no button');
  await page.close();
  // an SPBE-only user (Abel 2026-12-09): the panel, with SPBE examples and no word of BPT
  page = await open('?topik=spbe');
  await page.locator('#fab').click();
  const spbe = await S(page, `return r.querySelector('.bisa').textContent + '|' + [...r.querySelectorAll('.chips button')].map(b => b.textContent).join('|') + '|' + r.querySelector('.panel .t').textContent`);
  check(spbe.includes('SPBE') && !/\bBPT\b/.test(spbe.replace(/SPBE/g, '')) && spbe.includes('Asisten PERTA PAS'), 'SPBE-only panel: ' + spbe);
  await page.close();
  // the on-prem copy (peran.boot sets bpt_asisten false) and a boot without the flag: no button, even for Paket Max
  for (const q of ['?asisten=0', '?asisten=tanpa']) {
    page = await open(q);
    check(await page.evaluate(() => !document.getElementById('bpt-asisten')), `boot.bpt_asisten off (${q}) -> no button`);
    await page.close();
  }

  // chat flow
  page = await open();
  const host = await page.evaluate(() => { const s = getComputedStyle(document.getElementById('bpt-asisten')); return [s.position, s.right, s.bottom, s.zIndex]; });
  check(host.join() === 'fixed,20px,32px,1030', 'host fixed bottom-right (32px up) z 1030: ' + host);
  check((await S(page, `return r.querySelector('.kb').textContent`)) === ' · ketuk Alt kanan untuk bicara', 'Windows/Linux shows the right Alt tap');
  await page.locator('#fab').click();
  check(await S(page, `return r.querySelector('.panel').classList.contains('open') && r.querySelectorAll('.chips button').length === 4`), 'panel opens with 4 examples');
  check(await S(page, `return r.querySelectorAll('.bisa li').length >= 4 && r.querySelector('.bisa').textContent.includes('Excel')`), 'the empty chat lists what it can do');
  const iso = await S(page, `return [getComputedStyle(r.querySelector('.panel')).backgroundColor, getComputedStyle(r.querySelector('.fab')).color]`);
  check(!iso.some(c => c === 'rgb(255, 0, 0)'), 'Desk CSS does not reach the shadow root: ' + iso);
  check(await page.evaluate(() => getComputedStyle(document.getElementById('probe')).fontFamily === 'serif'), 'panel CSS does not leak into Desk');

  // the one round button: a wave to talk while the box is empty, an arrow once something is typed
  check((await S(page, `return r.getElementById('go').title + '|' + r.getElementById('go').querySelector('path').getAttribute('d').slice(0, 6)`)) === 'Bicara (ketuk Alt kanan)|M4 8.2', 'empty box: the wave, to talk');
  await page.locator('#q').click();
  await page.keyboard.type('T? <b>x</b>');
  check((await S(page, `return r.getElementById('go').title`)) === 'Kirim', 'typed: the arrow, to send');
  check(!(await page.evaluate(() => LOG.keysAtWindow.length)), 'typed keys never reach window shortcuts: ' + (await page.evaluate(() => LOG.keysAtWindow)));
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => LOG.calls.length === 1);
  await page.waitForTimeout(250);
  // the steps so far: the first one ticked, the current one (this request's only) pulsing
  const prog = await S(page, `return [...r.getElementById('langkah').children].map((d) => d.className + ':' + d.querySelector('.teks').textContent).join('|')`);
  check(prog === 'ok:Memahami pertanyaan|kini:Mencari di Retest Tabung…', 'progress follows only this request: ' + prog);
  await idle(page);
  const first = await S(page, `const m = r.querySelectorAll('.msg'); return {user: m[1].innerHTML, bot: m[2].querySelector('table') && m[2].querySelector('td[style]').style.textAlign, prog: r.getElementById('langkah').textContent + r.getElementById('prog').textContent}`);
  check(first.user === 'T? &lt;b&gt;x&lt;/b&gt;', 'user text escaped: ' + first.user);
  check(first.bot === 'right' && first.prog === '', 'answer table rendered, progress cleared');
  await S(page, `r.querySelector('.acts button').click()`);
  await page.waitForTimeout(50);
  check((await page.evaluate(() => LOG.copied[0] || '')).startsWith('1.452 tabung'), 'Salin copies the markdown');

  // errors keep the history valid; the next call carries user,assistant,user
  await page.locator('#q').fill('ERROR please');
  await page.keyboard.press('Enter');
  await idle(page, 2);
  check(await S(page, `return r.querySelector('.msg.err')?.textContent === 'Layanan AI sedang tidak bisa dihubungi.'`), 'error shown inline');
  await page.locator('#q').fill('dan kemarin?');
  await page.keyboard.press('Enter');
  await idle(page, 3);
  const calls = await page.evaluate(() => LOG.calls);
  check(calls.length === 3 && calls.every(c => c.method === 'bpt.asisten.tanya' && c.type === 'POST' && c.args === 'layar,messages,request_id,terbuka'), 'three POST calls to bpt.asisten.tanya with messages, request_id, terbuka, layar only: ' + calls.map(c => c.args));
  check(calls[2].roles === 'user,assistant,user' && calls[2].last === 'dan kemarin?', 'failed turn dropped from history: ' + calls[2].roles);
  await page.screenshot({path: OUT + 'asisten_panel.jpg', type: 'jpeg', quality: 85});

  // Enter while an answer is pending keeps the typed follow-up
  await page.locator('#q').fill('pertanyaan berikut');
  await page.keyboard.press('Enter');
  await page.locator('#q').fill('susulan');
  await page.keyboard.press('Enter');
  check((await page.locator('#q').inputValue()) === 'susulan', 'Enter while busy keeps the text');
  await idle(page, 4);
  check((await page.evaluate(() => LOG.calls.length)) === 4, 'the busy Enter sent nothing');
  await page.locator('#q').fill('');

  // a report: chart in the chat, three download buttons; PDF downloads, PowerPoint fails with a server message
  const posts = [];
  await page.route('**/api/method/bpt.asisten.unduh', route => {
    const r = route.request(), body = JSON.parse(r.postData());
    posts.push({csrf: r.headers()['x-frappe-csrf-token'], laporanIsString: typeof body.laporan === 'string', judul: JSON.parse(body.laporan).judul, format: body.format});
    return body.format === 'pdf'
      ? route.fulfill({status: 200, body: '%PDF-1.7 test', headers: {'Content-Type': 'application/pdf', 'Content-Disposition': 'attachment; filename=Afkir-2026-10-16.pdf'}})
      : route.fulfill({status: 417, contentType: 'application/json', body: JSON.stringify({exc_type: 'ValidationError', _server_messages: JSON.stringify([JSON.stringify({message: '<b>Bagian 1:</b> tidak ada data.'})])})});
  });
  await page.locator('#q').fill('buatkan laporan afkir');
  await page.keyboard.press('Enter');
  await idle(page, 5);
  const card = await S(page, `const m = [...r.querySelectorAll('.msg.b')].at(-1); return {svg: !!m.querySelector('svg'), buttons: [...m.querySelectorAll('.acts button')].map(b => b.textContent)}`);
  check(card.svg && card.buttons.join() === 'Salin,Excel,PDF,PowerPoint', 'report card: chart and Excel/PDF/PowerPoint buttons: ' + JSON.stringify(card));
  // the chat shows a chart alone and 10 rows of a table; a click opens the section large with every row
  const terlihat = `const m = [...r.querySelectorAll('.log .msg.b')].at(-1), sec = m.querySelectorAll('section'), vis = el => el && getComputedStyle(el).display !== 'none';`;
  const chat = await S(page, `${terlihat} return {tabelGrafik: vis(sec[0].querySelector('table')), baris: [...sec[1].querySelectorAll('tbody tr')].filter(vis).length, lagi: sec[1].querySelector('.lagi')?.textContent}`);
  check(!chat.tabelGrafik && chat.baris === 10 && chat.lagi === '10 dari 15 baris · klik tabel untuk melihat semua', 'chat preview: chart alone, 10 of 15 rows: ' + JSON.stringify(chat));
  await S(page, `[...r.querySelectorAll('.log .msg.b')].at(-1).querySelectorAll('section')[1].querySelector('table').click()`);
  const besar = await S(page, `const l = r.getElementById('lebar'), vis = el => getComputedStyle(el).display !== 'none'; return {buka: !l.hidden, baris: [...l.querySelectorAll('tbody tr')].filter(vis).length, lagi: !!l.querySelector('.lagi'), fokus: r.activeElement?.id}`);
  check(besar.buka && besar.baris === 15 && !besar.lagi && besar.fokus === 'lebarTutup', 'table click opens the modal with all 15 rows: ' + JSON.stringify(besar));
  await page.keyboard.press('Escape');
  check(await S(page, `return r.getElementById('lebar').hidden && r.activeElement?.tagName === 'TABLE'`), 'Esc closes the modal and focus goes back to the table');
  await S(page, `[...r.querySelectorAll('.log .msg.b')].at(-1).querySelector('section svg').dispatchEvent(new MouseEvent('click', {bubbles: true, composed: true}))`);
  check(await S(page, `const l = r.getElementById('lebar'), t = l.querySelector('table'); return !l.hidden && !!l.querySelector('svg') && t && getComputedStyle(t).display !== 'none'`), 'chart click opens the modal with the chart and its table');
  await page.screenshot({path: OUT + 'asisten_modal.jpg', type: 'jpeg', quality: 85});
  await S(page, `r.getElementById('lebar').click()`);
  check(await S(page, `return r.getElementById('lebar').hidden`), 'a click outside closes the modal');
  const [download] = await Promise.all([
    page.waitForEvent('download', {timeout: 5000}),
    S(page, `[...[...r.querySelectorAll('.msg.b')].at(-1).querySelectorAll('.acts button')].find(b => b.textContent === 'PDF').click()`),
  ]);
  check(download.suggestedFilename() === 'Afkir-2026-10-16.pdf', 'PDF downloads with the server filename: ' + download.suggestedFilename());
  await S(page, `[...[...r.querySelectorAll('.msg.b')].at(-1).querySelectorAll('.acts button')].find(b => b.textContent === 'PowerPoint').click()`);
  await page.waitForFunction(() => document.getElementById('bpt-asisten').shadowRoot.querySelector('.msg.b.err:last-child')?.textContent === 'Bagian 1: tidak ada data.', null, {timeout: 5000}).catch(() => {});
  check(await S(page, `return [...r.querySelectorAll('.msg.err')].at(-1)?.textContent === 'Bagian 1: tidak ada data.'`), 'a failed download shows the server message');
  check(posts.length === 2 && posts.every(p => p.csrf === 'tok-123' && p.laporanIsString && p.judul === 'Afkir') && posts.map(p => p.format).join() === 'pdf,pptx',
    'downloads POST the spec as a string with the CSRF header: ' + JSON.stringify(posts));
  check((await S(page, `return [...r.querySelectorAll('.acts button')].filter(b => b.disabled).length`)) === 0, 'buttons are enabled again');

  // "download excel" alone (Abel 2026-11-09): the last report's file, no question to the server, nothing in history
  await page.locator('#q').fill('download excel dan PDF-nya dong');
  await page.keyboard.press('Enter');
  for (let i = 0; i < 50 && posts.length < 4; i++) await page.waitForTimeout(100);  // posts is counted here, not in the page
  check((await page.evaluate(() => LOG.calls.length)) === 5 && posts.slice(2).map(p => p.format).join() === 'xlsx,pdf',
    'a typed download command fetches the last report, no tanya call: ' + JSON.stringify(posts.slice(2)));
  check(await S(page, `return [...r.querySelectorAll('.msg.b:not(.err)')].at(-1).textContent === 'Mengunduh laporan sebagai Excel dan PDF. Rinciannya ada di layar dan di file Excel dan PDF yang diunduh.'`), 'the panel says what it downloads');
  // inside a question: the report is made, then its PDF comes by itself
  const [auto] = await Promise.all([
    page.waitForEvent('download', {timeout: 5000}),
    page.locator('#q').fill('buat laporan afkir terus download pdf').then(() => page.keyboard.press('Enter')),
  ]);
  await idle(page, 6);
  check(auto.suggestedFilename() === 'Afkir-2026-10-16.pdf' && posts.at(-1).format === 'pdf', 'a report asked with "download pdf" downloads its PDF once made');
  // a typed report ends with the offer; a bare "iya" takes PDF and Excel, with no question to the server (Abel 2026-12-09)
  check(await S(page, `return [...r.querySelectorAll('.msg.b')].at(-1).lastElementChild.textContent === 'Mau laporan ini diunduh sebagai PDF atau Excel?'`), 'a typed report ends with the PDF/Excel offer');
  const nIya = posts.length;
  await page.locator('#q').fill('iya');
  await page.keyboard.press('Enter');
  for (let i = 0; i < 50 && posts.length < nIya + 2; i++) await page.waitForTimeout(100);
  check((await page.evaluate(() => LOG.calls.length)) === 6 && posts.slice(nIya).map(p => p.format).join() === 'pdf,xlsx',
    '"iya" to the offer downloads PDF and Excel, no tanya call: ' + JSON.stringify(posts.slice(nIya)));

  // camera moves: the panel opens BPT Live from another page, waits for the twin, then runs the moves in order
  await page.locator('#q').fill('tunjukkan stasiun 5 lalu zoom');
  await page.keyboard.press('Enter');
  await idle(page, 7);
  await page.waitForFunction(() => LOG.twin.length === 2, null, {timeout: 6000}).catch(() => {});
  const tw = await page.evaluate(() => ({routes: LOG.routes, twin: LOG.twin}));
  check(tw.routes.join() === 'bpt-live' && JSON.stringify(tw.twin) === '[{"aksi":"stasiun","stasiun":5},{"aksi":"zoom_masuk","kali":2}]',
    'camera moves open BPT Live and run in order: ' + JSON.stringify(tw));

  // new conversation, close
  await S(page, `r.getElementById('baru').click()`);
  await page.locator('#q').fill('lagi');
  await page.keyboard.press('Enter');
  await idle(page, 8);
  check((await page.evaluate(() => LOG.calls.at(-1).roles)) === 'user', 'Percakapan baru clears the history');
  const nPost = posts.length;
  await page.locator('#q').fill('download pdf');
  await page.keyboard.press('Enter');
  check(await S(page, `return [...r.querySelectorAll('.msg.b')].at(-1).textContent.startsWith('Belum ada laporan di chat ini.')`) && posts.length === nPost
    && (await page.evaluate(() => LOG.calls.length)) === 8, 'after a new conversation "download pdf" says there is no report and downloads nothing');
  await S(page, `r.getElementById('tutup').click()`);
  check(!(await S(page, `return r.querySelector('.panel').classList.contains('open')`)), 'close hides the panel');
  check(!page.errs.length, 'no console errors (chat): ' + page.errs);
  await page.close();

  // map moves go to bpt.live.twin.perintah like camera moves (BPT Live opens on its map); buka_halaman sets
  // frappe.route_options and routes after the answer shows, and leaves route_options alone without filters
  page = await open();
  await page.locator('#fab').click();
  const ask = async (q, n) => { await page.locator('#q').fill(q); await page.keyboard.press('Enter'); await idle(page, n); };
  await ask('tunjukkan MOR 3', 1);
  await page.waitForFunction(() => LOG.twin.length === 1, null, {timeout: 6000}).catch(() => {});
  await ask('kembali ke peta', 2);
  await page.waitForFunction(() => LOG.twin.length === 2, null, {timeout: 6000}).catch(() => {});
  const peta = await page.evaluate(() => ({routes: LOG.routes, twin: LOG.twin, ro: LOG.ro}));
  check(peta.routes.join() === 'bpt-live' && peta.ro[0] === null && JSON.stringify(peta.twin) === '[{"aksi":"mor","mor":3},{"aksi":"peta"}]',
    'map moves open BPT Live without a BPT and reach perintah: ' + JSON.stringify(peta));
  await ask('buka daftar retest afkir', 3);
  await ask('buka dokumen RTB-0000001', 4);
  const nav = await page.evaluate(() => ({routes: LOG.routes.slice(1), ro: LOG.ro.slice(1), at: LOG.answersAtRoute.slice(1), twin: LOG.twin.length}));
  check(nav.routes.join() === 'List/Retest Tabung,Form/Retest Tabung/RTB-0000001', 'buka_halaman routes there: ' + nav.routes);
  check(JSON.stringify(nav.ro) === '[{"status":["=","Afkir"],"berat_aktual":["<","4,95"]},null]', 'route_options set for the list only: ' + JSON.stringify(nav.ro));
  check(nav.at.join() === '4,5' && nav.twin === 2, 'it routes after the answer shows, and moves no camera: ' + JSON.stringify(nav));
  check(!page.errs.length, 'no console errors (navigation): ' + page.errs);
  await page.close();

  // ---------- voice: Gemini Live (Jesse 2026-12-07). The SDK is faked: the test plays Google's side through LIVE.cb.
  const PCM = Buffer.alloc(9600).toString('base64');  // 0.2 s of 24 kHz silence, as serverContent's inlineData
  const live = (page, n = 1) => page.waitForFunction(n => window.LIVE?.cb && LOG.sesi.length >= n, n, {timeout: 5000});
  const dari = (page, m) => page.evaluate(m => LIVE.cb.onmessage(m), m);
  const lihat = `const u = r.getElementById('utama'), go = r.getElementById('go'); return {open: r.querySelector('.panel').classList.contains('open'),
    bicara: u.classList.contains('bicara'), fab: r.getElementById('fab').classList.contains('on'), go: go.title, prog: r.getElementById('prog').textContent,
    keadaan: r.getElementById('keadaan').textContent, kata: r.getElementById('kata').textContent}`;

  // the right ⌥ tap opens the panel already talking; only a lone tap counts
  page = await open('?mac=1');
  check((await S(page, `return r.querySelector('.kb').textContent + '|' + r.getElementById('fab').title`)) === ' · ketuk ⌥ kanan untuk bicara|Asisten PERTA PAS · ketuk ⌥ kanan untuk bicara', 'a Mac shows the right ⌥ tap');
  check((await S(page, `return r.getElementById('fab').querySelector('img').getAttribute('src')`)) === '/assets/bpt/images/perta-pas-mark.svg', 'the corner button is the PERTA PAS mark');
  await page.keyboard.press('AltLeft');
  await page.keyboard.down('AltRight'); await page.keyboard.press('KeyE'); await page.keyboard.up('AltRight');
  await page.keyboard.down('AltRight'); await page.mouse.click(5, 5); await page.keyboard.up('AltRight');
  await page.keyboard.down('AltRight'); await page.waitForTimeout(1100); await page.keyboard.up('AltRight');
  check(!(await page.evaluate(() => LOG.sesi.length)), 'left ⌥, a ⌥ combination, ⌥ with a click and a long hold start nothing');
  await page.keyboard.press('AltRight');
  await live(page);
  let st = await S(page, lihat);
  check(st.open && st.bicara && st.fab && st.go === 'Akhiri percakapan suara', 'a tap of right ⌥ opens the panel talking, the button is the cross: ' + JSON.stringify(st));
  const sesi = await page.evaluate(() => ({sesi: LOG.sesi, opsi: LIVE.opsi, model: LIVE.model, config: LIVE.config}));
  check(sesi.sesi.length === 1 && sesi.sesi[0].csrf === 'tok-123' && 'terbuka' in sesi.sesi[0] && 'layar' in sesi.sesi[0], 'the token comes from bpt.suara.sesi with the CSRF header: ' + JSON.stringify(sesi.sesi));
  check(sesi.opsi.apiKey === 'auth_tokens/uji' && sesi.opsi.httpOptions.apiVersion === 'v1beta' && sesi.model === 'gemini-4-live' && sesi.config.responseModalities[0] === 'AUDIO',
    'the SDK connects with the single-use token on v1beta: ' + JSON.stringify(sesi));
  await page.waitForFunction(() => LIVE.sent.some(x => x.audio?.mimeType === 'audio/pcm;rate=16000' && x.audio.data.length > 1000), null, {timeout: 5000}).catch(() => {});
  check(await page.evaluate(() => LIVE.sent.some(x => x.audio?.mimeType === 'audio/pcm;rate=16000')), 'the microphone streams 16 kHz PCM');
  const orbSt = await S(page, `const o = r.querySelector('.orb>div'); return [o.dataset.state, !!o.querySelector('canvas')]`);
  check(orbSt[1] && ['listening', 'speaking', 'thinking'].includes(orbSt[0]), 'the orb (bundled canvas) follows the session: ' + orbSt);
  // what is heard is written under the orb and into the thread
  await dari(page, {serverContent: {inputTranscription: {text: 'berapa afkir '}}});
  await dari(page, {serverContent: {inputTranscription: {text: 'minggu ini?'}}});
  st = await S(page, lihat);
  check(st.kata === 'berapa afkir minggu ini?' && (await S(page, `return r.querySelector('.msg.u')?.textContent`)) === 'berapa afkir minggu ini?', 'the question is captioned and in the thread: ' + st.kata);
  // a tool call goes to bpt.suara.alat, the orb says what it reads, the answer goes back to Gemini
  await dari(page, {toolCall: {functionCalls: [{id: 't1', name: 'cari_data', args: {doctype: 'Retest Tabung'}}]}});
  await page.waitForTimeout(80);
  check((await S(page, lihat)).keadaan === 'Mencari di Retest Tabung…', 'while the tool runs the orb says what it reads');
  await page.waitForFunction(() => LIVE.tools.length === 1, null, {timeout: 3000}).catch(() => {});
  const t1 = await page.evaluate(() => ({alat: LOG.alat[0], resp: LIVE.tools[0]}));
  check(t1.alat?.name === 'cari_data' && t1.alat.args.doctype === 'Retest Tabung' && t1.alat.csrf === 'tok-123' && 'terbuka' in t1.alat && 'layar' in t1.alat,
    'the tool call is relayed to bpt.suara.alat: ' + JSON.stringify(t1.alat));
  check(t1.resp?.id === 't1' && t1.resp.name === 'cari_data' && t1.resp.response.result === '{"baris":[{"count_name":28}]}', 'its record goes back to Gemini: ' + JSON.stringify(t1.resp));
  // the spoken answer: audio plays, the words are captioned; the thread reads question, what was looked at, answer
  await dari(page, {serverContent: {modelTurn: {parts: [{inlineData: {data: PCM, mimeType: 'audio/pcm;rate=24000'}}]}, outputTranscription: {text: 'Ada 28 afkir.'}}});
  await dari(page, {serverContent: {turnComplete: true}});
  const urut = await S(page, `return [...r.getElementById('log').children].map(c => c.className + ':' + c.textContent.slice(0, 24)).join('|')`);
  check(urut.endsWith('msg u:berapa afkir minggu ini?|alat:Mencari di Retest Tabung|msg b lisan:Ada 28 afkir.'), 'thread order: question, tool, answer: ' + urut);
  // the user talks over the answer: its audio stops, nothing breaks
  await dari(page, {serverContent: {modelTurn: {parts: [{inlineData: {data: PCM, mimeType: 'audio/pcm;rate=24000'}}]}}});
  await dari(page, {serverContent: {interrupted: true}});
  // typed text during a voice session goes into it, not to Claude
  await page.locator('#q').fill('dan kemarin?');
  await page.keyboard.press('Enter');
  check(await page.evaluate(() => LIVE.sent.some(x => x.text === 'dan kemarin?') && !LOG.calls.length), 'typed text while talking goes into the voice session');
  await page.screenshot({path: OUT + 'asisten_suara.jpg', type: 'jpeg', quality: 85});
  // a second tap ends it; the thread comes back with the conversation; a typed follow-up to Claude knows what was said
  await page.keyboard.press('AltRight');
  st = await S(page, lihat);
  check(!st.bicara && !st.fab && st.go === 'Bicara (ketuk ⌥ kanan)' && (await page.evaluate(() => LIVE.closed)) === 1, 'a second tap ends the session: ' + JSON.stringify(st));
  await page.locator('#q').fill('lalu bulan lalu?');
  await page.keyboard.press('Enter');
  await idle(page, 1);
  const lanjut = await page.evaluate(() => LOG.calls[0]);
  check(lanjut.roles === 'user,assistant,user' && lanjut.first === 'berapa afkir minggu ini?' && lanjut.last === 'lalu bulan lalu?', 'the spoken turn is in the typed history: ' + JSON.stringify(lanjut));
  check(!page.errs.length, 'no console errors (voice): ' + page.errs);
  await page.close();

  // what the tools show: a report brings the thread back, unduh_laporan downloads it, camera moves and screens run
  page = await open();
  const unduhan = [];
  await page.route('**/api/method/bpt.asisten.unduh', route => {
    const b = JSON.parse(route.request().postData());
    unduhan.push({format: b.format, ringkasan: JSON.parse(b.laporan).ringkasan});
    return route.fulfill({status: 200, body: 'x', headers: {'Content-Type': 'application/pdf', 'Content-Disposition': 'attachment; filename=a.pdf'}});
  });
  await page.locator('#fab').click();
  await S(page, `r.getElementById('go').click()`);
  await live(page);
  const jawabAlat = (n) => page.waitForFunction(n => LIVE.tools.length >= n, n, {timeout: 3000}).catch(() => {});
  await dari(page, {serverContent: {inputTranscription: {text: 'buat laporan afkir'}}});
  await dari(page, {toolCall: {functionCalls: [{id: 'r1', name: 'buat_laporan', args: {judul: 'Afkir'}}]}});
  await jawabAlat(1);
  st = await S(page, lihat);
  const kartu = await S(page, `return [...[...r.querySelectorAll('.msg.b')].at(-1).querySelectorAll('.acts button')].map(b => b.textContent).join()`);
  check(!st.bicara && st.prog.startsWith('Sesi suara aktif') && kartu === 'Salin,Excel,PDF,PowerPoint', 'a report shows the thread, the session goes on: ' + JSON.stringify(st) + ' ' + kartu);
  await dari(page, {serverContent: {outputTranscription: {text: 'Laporan afkir sudah tampil.'}}});
  await dari(page, {serverContent: {turnComplete: true}});
  await dari(page, {toolCall: {functionCalls: [{id: 'u1', name: 'unduh_laporan', args: {format: ['pdf']}}]}});
  await jawabAlat(2);
  for (let i = 0; i < 30 && !unduhan.length; i++) await page.waitForTimeout(100);
  const u1 = await page.evaluate(() => ({resp: LIVE.tools[1], alat: LOG.alat.map(a => a.name)}));
  check(unduhan.length === 1 && unduhan[0].format === 'pdf' && unduhan[0].ringkasan === 'Laporan afkir sudah tampil.', 'unduh_laporan downloads the report, its summary the spoken answer: ' + JSON.stringify(unduhan));
  check(u1.resp.response.result === 'Unduhan dimulai.' && u1.alat.join() === 'buat_laporan', 'unduh_laporan is answered by the panel, never relayed: ' + JSON.stringify(u1));
  await dari(page, {toolCall: {functionCalls: [{id: 'u2', name: 'unduh_laporan', args: {format: ['zip']}}]}});
  await jawabAlat(3);
  check((await page.evaluate(() => LIVE.tools[2].response.error)) === 'Format harus xlsx, pdf atau pptx.' && unduhan.length === 1, 'an unknown format downloads nothing');
  await dari(page, {toolCall: {functionCalls: [{id: 'k1', name: 'kendali_twin', args: {aksi: 'stasiun', stasiun: 5}}]}});
  await jawabAlat(4);
  await page.waitForFunction(() => LOG.twin.length === 1, null, {timeout: 6000}).catch(() => {});
  await dari(page, {toolCall: {functionCalls: [{id: 'b1', name: 'buka_halaman', args: {jenis: 'daftar'}}]}});
  await jawabAlat(5);
  const nav2 = await page.evaluate(() => ({routes: LOG.routes, twin: LOG.twin, ro: LOG.ro}));
  check(nav2.routes.join() === 'bpt-live,List/Retest Tabung' && JSON.stringify(nav2.twin) === '[{"aksi":"stasiun","stasiun":5}]' && nav2.ro[1]?.status[1] === 'Afkir',
    'camera moves and screens run while talking: ' + JSON.stringify(nav2));
  // a cancelled call gets no answer; an unknown tool answers an error
  await dari(page, {toolCall: {functionCalls: [{id: 'c1', name: 'ringkasan_bpt', args: {}}]}});
  await dari(page, {toolCallCancellation: {ids: ['c1']}});
  await page.waitForTimeout(500);
  check(!(await page.evaluate(() => LIVE.tools.some(t => t.id === 'c1'))), 'a cancelled tool call is not answered');
  await dari(page, {toolCall: {functionCalls: [{id: 'x1', name: 'tidak_ada', args: {}}]}});
  await jawabAlat(6);
  check((await page.evaluate(() => LIVE.tools.at(-1))).response.error?.includes('tidak ada'), 'an unknown tool answers an error');
  // Google ends the connection at its limit: a note with "Mulai lagi", which starts a fresh session
  await dari(page, {goAway: {timeLeft: '1s'}});
  await page.evaluate(() => LIVE.cb.onclose());
  const note = await S(page, `const n = r.querySelector('.msg.note'); return n && n.firstChild.textContent + '|' + n.querySelector('button').textContent`);
  check(note === 'Sesi suara sudah mencapai batas waktunya.|Mulai lagi', 'the time limit leaves a note to start again: ' + note);
  await S(page, `r.querySelector('.msg.note button').click()`);
  await live(page, 2);
  check((await S(page, lihat)).bicara, '"Mulai lagi" starts a new session');
  // closing the panel ends it
  await S(page, `r.getElementById('tutup').click()`);
  check((await page.evaluate(() => LIVE.closed)) === 1 && !(await S(page, lihat)).open, 'closing the panel ends the session');
  check(!page.errs.length, 'no console errors (voice tools): ' + page.errs);
  await page.close();

  // a new session is told what was said before, first of all (Abel 2026-12-24: "Mulai lagi" started from nothing)
  page = await open();
  await page.locator('#fab').click();
  await S(page, `r.getElementById('go').click()`);
  await live(page);
  await page.waitForFunction(() => LIVE.sent.length > 0, null, {timeout: 5000}).catch(() => {});
  check(!(await page.evaluate(() => LIVE.sent.some(x => x.isi))), 'nothing said yet: no history sent');
  await dari(page, {serverContent: {inputTranscription: {text: 'berapa truk hari ini?'}}});
  await dari(page, {serverContent: {outputTranscription: {text: 'Ada 12 truk.'}, turnComplete: true}});
  // a session nobody talks in ends by itself: the microphone doesn't stay open for the whole hour
  await page.evaluate(() => { const asli = performance.now.bind(performance); performance.now = () => asli() + 170000; });
  await page.waitForTimeout(5500);
  check((await S(page, lihat)).bicara, 'under 3 quiet minutes the session goes on');
  await page.evaluate(() => { const asli = performance.now.bind(performance); performance.now = () => asli() + 20000; });
  await page.waitForFunction(() => LIVE.closed === 1, null, {timeout: 7000}).catch(() => {});
  const diam = await S(page, `const n = r.querySelector('.msg.note'); return n && n.firstChild.textContent + '|' + n.querySelector('button').textContent`);
  check(diam === 'Percakapan suara ditutup karena lama tidak ada yang bicara.|Mulai lagi', '3 quiet minutes end the session with a note: ' + diam);
  await S(page, `r.querySelector('.msg.note button').click()`);
  await page.waitForFunction(() => LIVE.closed === 0 && LIVE.sent.length > 0, null, {timeout: 5000}).catch(() => {}); // the new session's log
  const isi = await page.evaluate(() => LIVE.sent[0].isi);
  check(isi?.turnComplete === false && JSON.stringify(isi.turns) === '[{"role":"user","parts":[{"text":"berapa truk hari ini?"}]},{"role":"model","parts":[{"text":"Ada 12 truk."}]}]',
    'the new session starts from the conversation: ' + JSON.stringify(isi));

  // an SPBE screen (2026-12-24): opened on the SPBE asked for once its list is in, and then it is "SPBE ini"
  await page.evaluate(() => {
    const d = document.createElement('div'); d.innerHTML = '<select class="f-spbe"></select>'; document.body.append(d);
    frappe.pages['dokumen-spa-lo'] = d;
    d.firstChild.onchange = () => LOG.pilihan = d.firstChild.value;
    setTimeout(() => d.firstChild.innerHTML = '<option value="">Semua</option><option value="UJBS">Ujung Berung</option>', 700);
  });
  await dari(page, {toolCall: {functionCalls: [{id: 's1', name: 'ringkasan_spbe', args: {}}]}});
  await page.waitForTimeout(80);
  check((await S(page, lihat)).keadaan === 'Membaca ringkasan SPBE…', 'the SPBE summary has its own line');
  await page.waitForFunction(() => LOG.pilihan, null, {timeout: 4000}).catch(() => {});
  await dari(page, {toolCall: {functionCalls: [{id: 's2', name: 'ringkasan_bpt', args: {}}]}});
  await page.waitForFunction(() => LOG.alat.length === 2, null, {timeout: 3000}).catch(() => {});
  const spbeIni = await page.evaluate(() => ({route: LOG.route, pilihan: LOG.pilihan, layar: LOG.alat.at(-1)?.layar}));
  check(JSON.stringify(spbeIni) === '{"route":"dokumen-spa-lo","pilihan":"UJBS","layar":"UJBS"}', 'an SPBE page opens on its SPBE and tells it as the screen: ' + JSON.stringify(spbeIni));
  check(!page.errs.length, 'no console errors (voice memory): ' + page.errs);
  await page.close();

  // "bacakan …" typed: a voice session, the text sent into it once it opens, nothing to Claude
  page = await open();
  await page.locator('#fab').click();
  await page.locator('#q').fill('bacakan jumlah afkir hari ini');
  await page.keyboard.press('Enter');
  await live(page);
  await page.waitForFunction(() => LIVE.sent.some(x => x.text), null, {timeout: 3000}).catch(() => {});
  check(await page.evaluate(() => LIVE.sent.some(x => x.text === 'bacakan jumlah afkir hari ini') && !LOG.calls.length), 'a typed "bacakan" is asked by voice');
  // Percakapan baru ends the session and clears the thread
  await S(page, `r.getElementById('baru').click()`);
  check((await page.evaluate(() => LIVE.closed)) === 1 && !(await S(page, lihat)).bicara, 'Percakapan baru ends the voice session');
  await page.close();

  // no voice: a site without a Gemini key, a denied microphone, an insecure origin: an error in the chat, never a dialog
  for (const [q, origin, teks] of [
    ['?sesi=error', 'https://asisten.test', 'Asisten sedang tidak tersedia.'],
    ['?mic=tolak', 'https://asisten.test', 'Izinkan mikrofon di browser'],
    ['', 'http://asisten.test', 'Mikrofon hanya bisa dipakai lewat HTTPS'],
  ]) {
    page = await open(q, undefined, origin);
    await page.locator('#fab').click();
    await S(page, `r.getElementById('go').click()`);
    await page.waitForFunction(() => document.getElementById('bpt-asisten').shadowRoot.querySelector('.msg.err'), null, {timeout: 3000}).catch(() => {});
    st = await S(page, lihat);
    const err = await S(page, `return r.querySelector('.msg.err')?.textContent || ''`);
    check(err.startsWith(teks) && !st.bicara && st.go.startsWith('Bicara'), `no voice (${origin}${q}): the chat says why: ` + err);
    await page.close();
  }
  // BPT Live: the chat stays bottom-right there too (the twin moves its own panels left); phone width: the panel fits
  page = await open();
  await page.evaluate(() => document.body.setAttribute('data-route', 'bpt-live'));
  await page.locator('#fab').click();
  const kanan = await page.evaluate(() => { const h = document.getElementById('bpt-asisten'); const p = h.shadowRoot.querySelector('.panel').getBoundingClientRect(); return [getComputedStyle(h).right, Math.round(innerWidth - p.right)]; });
  check(kanan[0] === '20px' && kanan[1] === 20, 'BPT Live: button and panel stay on the right: ' + kanan);
  await page.close();
  page = await open('', {width: 390, height: 844});
  await page.locator('#fab').click();
  const ph = await S(page, `const b = r.querySelector('.panel').getBoundingClientRect(); return [Math.round(b.left), Math.round(b.right), Math.round(b.top)]`);
  check(ph[0] === 12 && ph[1] === 378 && ph[2] >= 0, 'phone: panel fits the screen: ' + ph);
  await page.screenshot({path: OUT + 'asisten_phone.jpg', type: 'jpeg', quality: 85});
  await page.close();

  // "Halo Perta" (Abel 2026-12-09): the header's mic button only with boot's flag
  page = await open('');
  await page.locator('#fab').click();
  check(await S(page, `return r.getElementById('halo').hidden`), 'no suara flag: no Halo Perta button');
  await page.close();
  await suaraUji();
  await haloUji();
} finally { await browser.close(); }

// The Asisten's own voice (Abel 2026-12-10): the mic modal's "Suara asisten" row opens the list, ▶ plays a sample, a
// click picks it on the server (bpt.suara.pilih) and the row shows it after a reload.
async function suaraUji() {
  const page = await open('?suara=1');
  const t = (q) => S(page, `return r.querySelector(${JSON.stringify(q)})?.innerText ?? null`);
  await page.locator('#fab').click();
  await S(page, `r.getElementById('halo').click()`);
  await page.waitForFunction(() => document.getElementById('bpt-asisten').shadowRoot.querySelector('.hm-pindah'), null, {timeout: 5000}).catch(() => {});
  check((await t('.hm-pindah') || '').includes('Raka'), 'the modal shows the Asisten voice row: ' + await t('.hm-pindah'));
  await S(page, `r.querySelector('.hm-pindah').click()`);
  check(await t('#hmJudul') === 'Suara asisten' && (await S(page, `return r.querySelectorAll('.hm-pilih').length`)) === 3, 'the row opens the voice list');
  check((await S(page, `return r.querySelector('.hm-pilih[aria-checked=true]')?.innerText`) || '').includes('Raka'), 'the site voice is ticked first');
  await page.waitForTimeout(400);  // the modal's fade-in
  await page.screenshot({path: OUT + 'asisten_suara_pilih.jpg', type: 'jpeg', quality: 85});
  // ▶ plays the sample and turns into a stop button; a second press stops it
  await S(page, `r.querySelector('[aria-label="Dengar contoh Rizky"]').click()`);
  await page.waitForTimeout(400);
  const main = await S(page, `const b = r.querySelector('[aria-label="Hentikan contoh Rizky"]'); return !!b`);
  check(main, 'the sample plays (the stop button shows)');
  await S(page, `r.querySelector('[aria-label="Hentikan contoh Rizky"]').click()`);
  check(await S(page, `return !!r.querySelector('[aria-label="Dengar contoh Rizky"]')`), 'pressed again, it stops');
  // a click picks it on the server
  await S(page, `[...r.querySelectorAll('.hm-pilih')].find(b => b.innerText.includes('Rizky')).click()`);
  await page.waitForTimeout(200);
  check((await S(page, `return r.querySelector('.hm-pilih[aria-checked=true]')?.innerText`) || '').includes('Rizky')
    && (await page.evaluate(() => localStorage.getItem('uji_suara'))) === 'id-id-podcaster-1'
    && (await t('.hm-pesan') || '').includes('percakapan berikutnya'), 'a click picks the voice: ' + await t('.hm-pesan'));
  await S(page, `[...r.querySelectorAll('#hm button')].find(b => b.textContent.trim() === 'Kembali').click()`);
  check((await t('.hm-pindah') || '').includes('Rizky'), 'back on the list, the row names the new voice');
  // Esc closes the modal from the voice list too
  await S(page, `r.querySelector('.hm-pindah').click()`);
  await page.keyboard.press('Escape');
  check(await S(page, `return r.getElementById('hm').hidden`), 'Esc closes the voice list');
  check(!page.errs.length, 'no page error in the voice picker: ' + page.errs.join(' | '));
  await page.close();
}

// The whole "Halo Perta" path in a browser whose fake microphone plays a recording on a loop: `say` (macOS) speaks
// "Halo Perta" with quiet around it, so the five takes record themselves, then the next "Halo Perta" opens the voice
// session (bpt.suara.sesi called); off, it never does.
async function haloUji() {
  const {execFileSync} = await import('child_process');
  const {readFileSync, writeFileSync} = await import('fs');
  const raw = OUT + 'halo_say.wav', wav = OUT + 'halo_mik.wav';
  execFileSync('say', ['-v', 'Damayanti', '--data-format=LEI16@16000', '-o', raw, 'Halo Perta']);
  const b = readFileSync(raw);
  let p = 12;
  while (b.toString('ascii', p, p + 4) !== 'data') p += 8 + b.readUInt32LE(p + 4);
  const pcm = b.subarray(p + 8, p + 8 + b.readUInt32LE(p + 4)), sunyi = Buffer.alloc(16000 * 2 * 1.2);
  const data = Buffer.concat([sunyi, pcm, sunyi]), h = Buffer.alloc(44);
  h.write('RIFF', 0); h.writeUInt32LE(36 + data.length, 4); h.write('WAVEfmt ', 8); h.writeUInt32LE(16, 16); h.writeUInt16LE(1, 20);
  h.writeUInt16LE(1, 22); h.writeUInt32LE(16000, 24); h.writeUInt32LE(32000, 28); h.writeUInt16LE(2, 32); h.writeUInt16LE(16, 34);
  h.write('data', 36); h.writeUInt32LE(data.length, 40);
  writeFileSync(wav, Buffer.concat([h, data]));
  const br = await chromium.launch({executablePath: exe, headless: true, args: ['--use-fake-device-for-media-stream',
    '--use-fake-ui-for-media-stream', '--autoplay-policy=no-user-gesture-required', `--use-file-for-fake-audio-capture=${wav}`]});
  try {
    // a server row of another shape is dropped, and the first version's browser-only voice is cleared: nothing listens
    const rusak = await br.newContext({permissions: ['microphone']});
    await rusak.addInitScript(() => {
      localStorage.setItem('bpt_halo:tes@contoh.test', JSON.stringify({v: 1, templates: 'x', ambang: 5}));
      localStorage.setItem('uji_halo_server', JSON.stringify([{id: 'SH-00009', nama: 'x', templat: 'x', ambang: 5}]));
    });
    const pr = await rusak.newPage();
    const errR = []; pr.on('pageerror', e => errR.push(e.message));
    await pr.route('https://asisten.test/**', serve);
    await pr.goto('https://asisten.test/index.html?suara=1');
    await pr.waitForTimeout(800);
    const r0 = await S(pr, `const b = r.getElementById('halo'); return [b.hidden, b.title, b.classList.contains('dengar')]`);
    const lama = await pr.evaluate(() => localStorage.getItem('bpt_halo:tes@contoh.test'));
    check(!r0[0] && r0[1].startsWith('Daftarkan suara') && !r0[2] && lama === null && !errR.length,
      'a malformed voice is dropped, the old browser copy cleared: ' + JSON.stringify(r0) + lama + errR.join(' | '));
    await rusak.close();
    const ctx = await br.newContext({viewport: {width: 1440, height: 860}, permissions: ['microphone']});
    const page = await ctx.newPage();
    const errs = []; page.on('pageerror', e => errs.push(e.message));
    await page.route('https://asisten.test/**', serve);
    await page.goto('https://asisten.test/index.html?suara=1');
    const btn = () => S(page, `const b = r.getElementById('halo'); return {hidden: b.hidden, pressed: b.getAttribute('aria-pressed'), title: b.title, dengar: b.classList.contains('dengar')}`);
    const modal = () => S(page, `const m = r.getElementById('hm'); return m.hidden ? null : r.getElementById('hmJudul').textContent + ' | ' + r.getElementById('hmIsi').innerText`);
    const klik = (teks) => S(page, `[...r.querySelectorAll('#hm button')].find(b => b.textContent.trim() === ${JSON.stringify(teks)} || b.getAttribute('aria-label') === ${JSON.stringify(teks)}).click()`);
    let s = await btn();
    check(!s.hidden && s.pressed === 'false' && s.title.startsWith('Daftarkan suara'), 'Halo Perta not registered yet: ' + JSON.stringify(s));
    await page.locator('#fab').click();
    // the mic button opens the modal: an introduction first, nothing recorded yet
    await S(page, `r.getElementById('halo').click()`);
    check((await modal() || '').includes('Mulai rekam'), 'the mic button opens the modal with an introduction: ' + await modal());
    await page.screenshot({path: OUT + 'asisten_halo_intro.jpg', type: 'jpeg', quality: 85});
    await page.locator('#hm button', {hasText: 'Mulai rekam'}).click();  // a real click: the browser lets the recording's AudioContext run
    await page.waitForFunction(() => document.getElementById('bpt-asisten').shadowRoot.querySelector('.titik .kini'), null, {timeout: 10000}).catch(() => {});
    check((await modal() || '').includes('Rekaman 1 dari 5') || (await modal() || '').includes('dari 5'), 'recording shows the first take: ' + await modal());
    await page.screenshot({path: OUT + 'asisten_halo_rekam.jpg', type: 'jpeg', quality: 85});
    // a click on the backdrop never drops a recording
    await S(page, `r.getElementById('hm').dispatchEvent(new MouseEvent('click', {bubbles: true}))`);
    check(await modal() !== null, 'a backdrop click keeps the recording');
    await page.waitForFunction(() => document.getElementById('bpt-asisten').shadowRoot.getElementById('hmNama'), null, {timeout: 60000}).catch(() => {});
    check((await modal() || '').includes('Nama suara (opsional)'), 'five takes recorded, then an optional name: ' + await modal());
    await page.screenshot({path: OUT + 'asisten_halo_nama.jpg', type: 'jpeg', quality: 85});
    await klik('Simpan suara');  // left empty: the server names it
    await page.waitForFunction(() => document.getElementById('bpt-asisten').shadowRoot.getElementById('hmIsi').textContent.includes('tersimpan'), null, {timeout: 5000}).catch(() => {});
    check((await modal() || '').includes('Suara 1” tersimpan') && (await modal()).includes('SH-00001'), 'saved without a name as "Suara 1", listed with its Voice ID: ' + await modal());
    const kirim = await page.evaluate(() => (LOG.halo || []).find(x => x.method === 'bpt.halo.simpan')?.body);
    const tpl = kirim && JSON.parse(kirim.templat);
    check(tpl?.length === 5 && tpl.every(t => t.every(c => c.length === 12)) && kirim.ambang > 0 && Object.keys(kirim).sort().join() === 'ambang,nama,templat',
      'only the features go to the server');
    // rename from the list
    await klik('Ganti nama Suara 1');
    await S(page, `const i = r.querySelector('#hm .hm-baris input'); i.value = 'Suara Uji'; i.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter'}))`);
    await page.waitForTimeout(300);
    check((await modal() || '').includes('Suara Uji') && (await page.evaluate(() => localStorage.getItem('uji_halo_server'))).includes('Suara Uji'),
      'Ganti nama renames on the server: ' + await modal());
    await page.screenshot({path: OUT + 'asisten_halo_daftar.jpg', type: 'jpeg', quality: 85});
    // Esc closes the modal; the next "Halo Perta" on the loop starts the conversation
    await S(page, `r.getElementById('hm').dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))`);
    check(await modal() === null, 'Esc closes the modal');
    await page.waitForFunction(() => LOG.sesi.length > 0, null, {timeout: 15000}).catch(() => {});
    check(await page.evaluate(() => LOG.sesi.length === 1), '"Halo Perta" starts the voice session: ' + await page.evaluate(() => LOG.sesi.length));
    s = await btn();
    check(s.pressed === 'true' && !s.dengar, 'while talking the wake listener is off: ' + JSON.stringify(s));
    // switched off in the modal: the conversation ended, nothing listens and nothing starts again
    await S(page, `r.getElementById('go').click()`);
    await S(page, `r.getElementById('halo').click()`);
    await S(page, `r.querySelector('#hm .sk').click()`);
    const n = await page.evaluate(() => LOG.sesi.length);
    await page.waitForTimeout(5000);
    s = await btn();
    check(s.pressed === 'false' && !s.dengar && (await modal() || '').includes('Mati di browser ini'), 'Halo Perta off: ' + JSON.stringify(s));
    check(await page.evaluate((n) => LOG.sesi.length === n, n), 'off: "Halo Perta" starts nothing');
    await page.screenshot({path: OUT + 'asisten_halo.jpg', type: 'jpeg', quality: 85});
    await page.reload();
    await page.waitForTimeout(1000);
    s = await btn();
    check(s.pressed === 'false' && s.title.includes('mati'), 'the voice comes back from the server, off is kept after a reload: ' + JSON.stringify(s));
    // Hapus asks first, then deletes on the server
    await page.locator('#fab').click();
    await S(page, `r.getElementById('halo').click()`);
    await klik('Hapus Suara Uji');
    check((await modal() || '').includes('Hapus “Suara Uji”?'), 'Hapus asks first: ' + await modal());
    await klik('Hapus');
    await page.waitForTimeout(300);
    s = await btn();
    check(s.title.startsWith('Daftarkan suara') && (await page.evaluate(() => localStorage.getItem('uji_halo_server'))) === '[]' && (await modal() || '').includes('Mulai rekam'),
      'Hapus deletes the voice on the server: ' + JSON.stringify(s));
    check(!errs.length, 'Halo Perta: no JS error: ' + errs.join(' | '));
  } finally { await br.close(); }
}
console.log(fails.length ? 'FAIL\n- ' + fails.join('\n- ') : 'asistentest ok');
process.exitCode = fails.length ? 1 : 0;
