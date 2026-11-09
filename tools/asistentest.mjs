// Test the bundled Asisten BPT panel outside Frappe: role gate, CSS isolation, key isolation, chat history,
// progress, errors, voice in/out (faked), mute, BPT Live placement, phone width. No server or API call.
// Tests the last `bench build --app bpt` (bpt/public/dist); screenshots land in out/.
import {chromium} from 'playwright-core';
import {mkdirSync, readdirSync, statSync} from 'fs';

const APP = new URL('../bpt/public/', import.meta.url).pathname, OUT = new URL('out/', import.meta.url).pathname;
const BUNDLE = readdirSync(APP + 'dist/js').filter(f => /^asisten\.bundle\.[^.]+\.js$/.test(f)).map(f => APP + 'dist/js/' + f)
  .sort((a, b) => statSync(b).mtimeMs - statSync(a).mtimeMs)[0];
const serve = route => {
  const f = new URL(route.request().url()).pathname.slice(1);
  return f === 'index.html' ? route.fulfill({path: new URL('asistentest.html', import.meta.url).pathname})
    : f === 'asisten.bundle.js' ? route.fulfill({path: BUNDLE}) : route.fulfill({status: 404});
};
const exe = process.env.BPT_CHROME || undefined;  // unset: the Chromium build of the pinned playwright-core
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: exe, headless: true});
const fails = [], check = (ok, what) => { if (!ok) fails.push(what); };

async function open(query = '', viewport = {width: 1440, height: 860}, origin = 'https://asisten.test') {
  const page = await browser.newPage({viewport});
  const errs = []; page.on('pageerror', e => errs.push(e.message)); page.on('console', m => m.type() === 'error' && !m.text().startsWith('Failed to load resource') && errs.push(m.text()));
  await page.route(origin + '/**', serve);
  await page.goto(`${origin}/index.html${query}`);
  page.errs = errs;
  return page;
}
// wait until the n-th call was answered: the send button is enabled again
const idle = (page, n = 1) => page.waitForFunction(n => LOG.calls.length >= n && !document.getElementById('bpt-asisten').shadowRoot.getElementById('kirim').disabled, n, {timeout: 5000});
const S = (page, js) => page.evaluate(`(() => { const r = document.getElementById('bpt-asisten')?.shadowRoot; ${js} })()`);

try {
  // role gate
  let page = await open('?role=none');
  check(await page.evaluate(() => !document.getElementById('bpt-asisten')), 'no BPT User role -> no button');
  await page.close();
  // the on-prem copy (peran.boot sets bpt_asisten false) and a boot without the flag: no button, even for Paket Max
  for (const q of ['?asisten=0', '?asisten=tanpa']) {
    page = await open(q);
    check(await page.evaluate(() => !document.getElementById('bpt-asisten')), `boot.bpt_asisten off (${q}) -> no button`);
    await page.close();
  }

  // chat flow on a secure origin without speech support: mic hidden
  page = await open();
  const host = await page.evaluate(() => { const s = getComputedStyle(document.getElementById('bpt-asisten')); return [s.position, s.right, s.bottom, s.zIndex]; });
  check(host.join() === 'fixed,20px,32px,1030', 'host fixed bottom-right (32px up) z 1030: ' + host);
  check((await S(page, `return r.querySelector('.kb').textContent`)) === ' · ketuk Alt kanan untuk bicara', 'Windows/Linux shows the right Alt tap');
  check(await S(page, `return getComputedStyle(r.getElementById('mic')).display === 'none'`), 'mic hidden without SpeechRecognition');
  await page.locator('#fab').click();
  check(await S(page, `return r.querySelector('.panel').classList.contains('open') && r.querySelectorAll('.chips button').length === 3`), 'panel opens with 3 examples');
  const iso = await S(page, `return [getComputedStyle(r.querySelector('.panel')).backgroundColor, getComputedStyle(r.querySelector('.fab')).color]`);
  check(!iso.some(c => c === 'rgb(255, 0, 0)'), 'Desk CSS does not reach the shadow root: ' + iso);
  check(await page.evaluate(() => getComputedStyle(document.getElementById('probe')).fontFamily === 'serif'), 'panel CSS does not leak into Desk');

  await page.locator('#q').click();
  await page.keyboard.type('T? <b>x</b>');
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
  check(!(await page.evaluate(() => LOG.spoken.length)), 'typed question is not spoken');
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
  check(calls.length === 3 && calls.every(c => c.method === 'bpt.asisten.tanya' && c.type === 'POST' && c.bicara === 0), 'three POST calls to bpt.asisten.tanya, typed: not spoken');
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
    'a spoken/typed download command fetches the last report, no tanya call: ' + JSON.stringify(posts.slice(2)));
  check(await S(page, `return [...r.querySelectorAll('.msg.b:not(.err)')].at(-1).textContent === 'Mengunduh laporan sebagai Excel dan PDF. Rinciannya ada di layar dan di file Excel dan PDF yang diunduh.'`), 'the panel says what it downloads');
  // inside a question: the report is made, then its PDF comes by itself
  const [auto] = await Promise.all([
    page.waitForEvent('download', {timeout: 5000}),
    page.locator('#q').fill('buat laporan afkir terus download pdf').then(() => page.keyboard.press('Enter')),
  ]);
  await idle(page, 6);
  check(auto.suggestedFilename() === 'Afkir-2026-10-16.pdf' && posts.at(-1).format === 'pdf', 'a report asked with "download pdf" downloads its PDF once made');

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

  // voice: a tap of right ⌥ listens with the chat closed (the button and a pill show it), what is heard is sent after a 2 s
  // pause, an answer with a table opens the chat and it is spoken; mute silences it
  page = await open('?voice=1&mac=1');
  check((await S(page, `return r.querySelector('.kb').textContent + '|' + r.getElementById('fab').title`)) === ' · ketuk ⌥ kanan untuk bicara|Asisten BPT · ketuk ⌥ kanan untuk bicara', 'a Mac shows the right ⌥ tap');
  check(!(await S(page, `return getComputedStyle(r.getElementById('mic')).display === 'none'`)), 'mic shown with SpeechRecognition on a secure origin');
  const closed = `const p = r.getElementById('pill'); return {open: r.querySelector('.panel').classList.contains('open'), on: r.getElementById('fab').classList.contains('on'), pill: getComputedStyle(p).display === 'none' ? '' : p.textContent}`;
  // only a lone tap of the right ⌥ counts: not the left one, not a ⌥ combination (shortcuts, ⌥+e accents), not a long hold
  await page.keyboard.press('AltLeft');
  await page.keyboard.down('AltRight'); await page.keyboard.press('KeyE'); await page.keyboard.up('AltRight');
  await page.keyboard.down('AltRight'); await page.mouse.click(5, 5); await page.keyboard.up('AltRight');
  await page.keyboard.down('AltRight'); await page.waitForTimeout(1100); await page.keyboard.up('AltRight');
  check((await page.evaluate(() => LOG.recStarted)) === 0, 'left ⌥, a ⌥ combination, ⌥ with a click and a long hold do not listen');
  await page.keyboard.press('AltRight');
  const v0 = await S(page, closed);
  check(!v0.open && v0.on && v0.pill === 'Mendengarkan…', 'a tap of right ⌥ listens with the chat closed: ' + JSON.stringify(v0));
  await page.waitForTimeout(1500);
  const v1 = await S(page, closed);
  check(!v1.open && v1.on && v1.pill === 'berapa tabung hari ini' && !(await page.evaluate(() => LOG.calls.length)), 'it keeps listening through a short pause, the pill shows the words: ' + JSON.stringify(v1));
  await page.waitForFunction(() => document.getElementById('bpt-asisten').shadowRoot.getElementById('pill').textContent === 'Mencari di Retest Tabung…', null, {timeout: 2000});
  const v1b = await S(page, closed);
  check(!v1b.open && !v1b.on && (await page.evaluate(() => LOG.recStopped)) === 1, 'after about 2 s of silence it stops and sends, chat still closed: ' + JSON.stringify(v1b));
  await page.screenshot({path: OUT + 'asisten_voice.jpg', type: 'jpeg', quality: 85, clip: {x: 1040, y: 760, width: 400, height: 100}});
  await idle(page, 1);
  const v2 = await S(page, closed);
  const vl = await S(page, `return [...r.querySelectorAll('.msg')].map(m => m.className.replace('msg ', '')).join()`);
  check(v2.open && !v2.on && v2.pill === '' && vl === 'u,b', 'an answer with a table opens the chat with the question and answer: ' + JSON.stringify(v2) + ' ' + vl);
  const v = await page.evaluate(() => ({rec: LOG.recStarted, last: LOG.calls.at(-1)?.last, bicara: LOG.calls.at(-1)?.bicara, spoken: LOG.spoken}));
  check(v.rec === 1 && v.last === 'berapa tabung hari ini' && v.bicara === 1, 'one tap listens and sends the transcript: ' + JSON.stringify(v));
  check(v.spoken[0] === '1.452 tabung diretest, 28 afkir.|id-ID', 'voice question answered aloud in id-ID');
  // a second tap stops at once and sends, without waiting for the pause
  await S(page, `r.getElementById('tutup')?.click()`);
  await page.keyboard.press('AltRight'); await page.waitForTimeout(300); await page.keyboard.press('AltRight');
  await page.waitForFunction(() => LOG.calls.length === 2, null, {timeout: 700}).catch(() => {});
  check((await page.evaluate(() => [LOG.calls.length, LOG.recStopped])).join() === '2,2', 'a second tap stops listening and sends right away');
  await idle(page, 2);
  await S(page, `r.getElementById('mute').click()`);
  await S(page, `r.getElementById('mic').click()`);
  await idle(page, 3);
  check((await page.evaluate(() => [LOG.spoken.length, localStorage.getItem('bpt-asisten-senyap')])).join() === '2,1', 'mute silences the next answer and is remembered');
  // Enter while listening sends the words once: the recognizer is dropped, so its late result is no second question
  await S(page, `r.getElementById('mic').click()`); await page.waitForTimeout(300);
  await S(page, `r.getElementById('q').focus()`); await page.keyboard.press('Enter');
  await page.waitForTimeout(2600);
  check((await page.evaluate(() => [LOG.calls.length, LOG.calls.at(-1).last])).join() === '4,berapa tabung hari ini' && !(await S(page, closed)).on, 'Enter while listening sends once and stops listening');
  check(!page.errs.length, 'no console errors (voice): ' + page.errs);
  await page.close();

  // spoken moves, screens and plain answers keep the chat closed (spoken, and the pill shows the answer); a report opens it
  page = await open('?voice=1');
  const lisan = async (u, n) => { await page.evaluate(u => (window.UCAP = u), u); await page.keyboard.press('AltRight'); await idle(page, n); return S(page, closed); };
  let w = await lisan('ke stasiun 5', 1);
  check(!w.open && w.pill === 'Menuju stasiun 5.', 'a spoken camera move keeps the chat closed, the pill shows the answer: ' + JSON.stringify(w));
  await page.waitForFunction(() => LOG.twin.length >= 2, null, {timeout: 5000}).catch(() => {});
  check((await page.evaluate(() => [LOG.twin.length, LOG.spoken.at(-1)])).join() === '2,Menuju stasiun 5.|id-ID', 'the move runs and is spoken');
  w = await lisan('buka daftar afkir', 2);
  check(!w.open && w.pill === 'Dibuka.' && (await page.evaluate(() => LOG.routes.at(-1))) === 'List/Retest Tabung', 'a spoken screen opens it with the chat closed: ' + JSON.stringify(w));
  w = await lisan('buat laporan afkir', 3);
  const lap = await S(page, `return [...[...r.querySelectorAll('.msg.b')].at(-1).querySelectorAll('.acts button')].map(b => b.textContent).join()`);
  check(w.open && w.pill === '' && lap === 'Salin,Excel,PDF,PowerPoint', 'a spoken report opens the chat with its buttons: ' + JSON.stringify(w) + ' ' + lap);
  check(!page.errs.length, 'no console errors (voice, closed): ' + page.errs);
  await page.close();

  // ElevenLabs' voice (bpt.suara.ucap, Abel 2026-11-08): the answer's token plays the server's audio instead of the browser's
  // voice; a failed call falls back to the browser's voice; mute while the audio loads plays nothing
  const ucapkan = async (page, u, n) => { await page.evaluate(u => (window.UCAP = u), u); await page.keyboard.press('AltRight'); await idle(page, n); };
  page = await open('?voice=1&tts=ok');
  await ucapkan(page, 'ke stasiun 5', 1);
  await page.waitForFunction(() => LOG.audio.length === 1, null, {timeout: 3000}).catch(() => {});
  let t = await page.evaluate(() => ({ucap: LOG.ucap, audio: LOG.audio, spoken: LOG.spoken}));
  check(t.ucap.length === 1 && t.ucap[0].token === 'tkn-1' && t.ucap[0].csrf === 'tok-123' && t.audio.join() === 'blob:' && !t.spoken.length,
    'a spoken answer with a token plays its audio, not the browser voice: ' + JSON.stringify(t));
  check(!page.errs.length, 'no console errors (ElevenLabs): ' + page.errs);
  await page.close();
  page = await open('?voice=1&tts=gagal');
  await ucapkan(page, 'ke stasiun 5', 1);
  await page.waitForTimeout(500);
  t = await page.evaluate(() => ({ucap: LOG.ucap.length, audio: LOG.audio, spoken: LOG.spoken}));
  // Abel 2026-11-09: never the browser's female voice once the site has an ElevenLabs key; the answer says so instead
  check(t.ucap === 1 && !t.audio.length && !t.spoken.length, 'a failed voice call stays silent, no browser voice: ' + JSON.stringify(t));
  check(await S(page, `return [...r.querySelectorAll('.msg.b')].at(-1).querySelector('.catatan')?.textContent === 'Suara tidak tersedia saat ini.'`), 'the answer notes the missing voice');
  check(!page.errs.length && !(await S(page, `return r.querySelectorAll('.msg.err').length`)), 'no error shown for a failed voice call: ' + page.errs);
  await page.close();
  page = await open('?voice=1&tts=ok&tunda=800');
  // not ucapkan: it waits for the answer, which now waits for the audio
  await page.evaluate(() => (window.UCAP = 'ke stasiun 5'));
  await page.keyboard.press('AltRight');
  await page.waitForFunction(() => LOG.ucap.length === 1, null, {timeout: 3000}).catch(() => {});
  await S(page, `r.getElementById('mute').click()`);
  await page.waitForTimeout(1000);
  t = await page.evaluate(() => ({ucap: LOG.ucap.length, audio: LOG.audio, spoken: LOG.spoken}));
  check(t.ucap === 1 && !t.audio.length && !t.spoken.length, 'mute while the audio loads plays nothing: ' + JSON.stringify(t));
  await page.close();

  // Abel 2026-11-09: a download asked by voice starts only after the voice has said "Mengunduh laporan sebagai …"
  page = await open('?voice=1&tts=ok');
  const diunduh = [];
  await page.route('**/api/method/bpt.asisten.unduh', route => {
    diunduh.push(JSON.parse(route.request().postData()).format);
    return route.fulfill({status: 200, body: 'x', headers: {'Content-Type': 'application/pdf', 'Content-Disposition': 'attachment; filename=a.pdf'}});
  });
  const akhiri = () => page.evaluate(() => LOG.pemutar.at(-1).onended());
  await ucapkan(page, 'buat laporan afkir terus download pdf', 1);
  await page.waitForFunction(() => LOG.audio.length === 1, null, {timeout: 3000}).catch(() => {});
  await page.waitForTimeout(300);
  check((await page.evaluate(() => LOG.calls[0].unduh)) === 'pdf' && !diunduh.length, 'a spoken "… download pdf" sends unduh and waits while the voice plays: ' + diunduh);
  await akhiri();
  await page.waitForTimeout(300);
  check(diunduh.join() === 'pdf', 'the PDF starts when the voice ends: ' + diunduh);
  await page.evaluate(() => (window.UCAP = 'download excel'));
  await page.keyboard.press('AltRight');
  await page.waitForFunction(() => LOG.audio.length === 2, null, {timeout: 5000}).catch(() => {});
  await page.waitForTimeout(300);
  t = await page.evaluate(() => ({calls: LOG.calls.length, ucapanUnduh: LOG.ucapanUnduh, token: LOG.ucap.at(-1)?.token}));
  check(t.calls === 1 && t.ucapanUnduh.join() === 'xlsx' && t.token === 'tkn-unduh' && diunduh.join() === 'pdf',
    '"download excel" alone speaks its fixed line first, no tanya, no download yet: ' + JSON.stringify(t) + ' ' + diunduh);
  check(await S(page, `return [...r.querySelectorAll('.msg.b')].at(-1).textContent === 'Mengunduh laporan sebagai Excel. Rinciannya ada di layar dan di file Excel yang diunduh.'`), 'the panel shows the same line');
  await akhiri();
  await page.waitForTimeout(300);
  check(diunduh.join() === 'pdf,xlsx', 'the Excel starts when that line ends: ' + diunduh);
  check(!page.errs.length, 'no console errors (download by voice): ' + page.errs);
  await page.close();

  // Abel 2026-11-09: "pakai suara" in a typed question answers aloud; the answer shows only once its audio is ready, with
  // "Menyiapkan suara…" as the step meanwhile (the voice used to start ~5 s after the text)
  page = await open('?tts=ok&tunda=800');
  await S(page, `r.getElementById('fab').click()`);
  await page.locator('#q').fill('berapa tabung hari ini, jawab pakai suara');
  await page.keyboard.press('Enter');
  await page.waitForFunction(() => LOG.ucap.length === 1, null, {timeout: 3000}).catch(() => {});
  await page.waitForTimeout(100);
  const tunggu = await S(page, `return {msg: r.querySelectorAll('.msg').length, langkah: r.getElementById('langkah').textContent}`);
  check(tunggu.msg === 2 && tunggu.langkah.includes('Menyiapkan suara'), 'the answer waits for its audio, the step says so: ' + JSON.stringify(tunggu));
  await idle(page);
  await page.waitForTimeout(100);
  t = await page.evaluate(() => ({bicara: LOG.calls[0].bicara, audio: LOG.audio.length, spoken: LOG.spoken}));
  const sesudah = await S(page, `return r.querySelectorAll('.msg').length`);
  check(t.bicara === 1 && t.audio === 1 && !t.spoken.length && sesudah === 3, 'a typed "pakai suara" is answered aloud: ' + JSON.stringify(t) + ' ' + sesudah);
  check(!page.errs.length, 'no console errors (typed voice): ' + page.errs);
  await page.close();

  // Safari quirks: an error with no "end" must not leave the mic stuck; a result never marked final is still sent
  page = await open('?voice=1&sr=error');
  await page.keyboard.press('AltRight');
  await page.waitForTimeout(250);
  const se = await S(page, `return {open: r.querySelector('.panel').classList.contains('open'), on: r.getElementById('fab').classList.contains('on'), prog: r.getElementById('prog').textContent}`);
  check(se.open && !se.on && se.prog.includes('Siri atau Dikte'), 'Safari service error: chat opens with the Siri/Dikte hint, mic reset: ' + JSON.stringify(se));
  await page.keyboard.press('AltRight');
  check((await page.evaluate(() => LOG.recStarted)) === 2, 'after an error with no end, a tap listens again');
  await page.close();
  page = await open('?voice=1&sr=nofinal');
  await page.keyboard.press('AltRight');
  await page.waitForFunction(() => LOG.calls.length === 1, null, {timeout: 3500}).catch(() => {});
  check((await page.evaluate(() => LOG.calls[0]?.last)) === 'berapa tabung hari ini', 'a result never marked final is sent after the pause');
  await page.close();
  // Chrome's end after an error sends nothing: the words stay in the box and the hint stays
  page = await open('?voice=1&sr=neterr');
  await page.keyboard.press('AltRight');
  await page.waitForTimeout(2600);
  const ne = await S(page, `return {open: r.querySelector('.panel').classList.contains('open'), q: r.getElementById('q').value, prog: r.getElementById('prog').textContent}`);
  check(ne.open && ne.q === 'berapa tabung' && ne.prog === 'Suara tidak terbaca, coba lagi.' && !(await page.evaluate(() => LOG.calls.length)), 'an error then end: nothing sent, words and hint kept: ' + JSON.stringify(ne));
  await page.close();
  // nothing said: it stops by itself after about 8 s, sends nothing and leaves the chat closed; a typed draft is not sent
  page = await open('?voice=1&sr=sunyi');
  await page.keyboard.press('AltRight');
  await page.waitForTimeout(8300);
  const ss = await S(page, closed);
  check(!ss.open && !ss.on && ss.pill === '' && !(await page.evaluate(() => LOG.calls.length)), 'silence: it stops listening, sends nothing, chat closed: ' + JSON.stringify(ss));
  await S(page, `r.getElementById('q').value = 'draf belum dikirim'`);
  await page.keyboard.press('AltRight');
  await page.waitForTimeout(8300);
  const sd = await S(page, `return {open: r.querySelector('.panel').classList.contains('open'), q: r.getElementById('q').value}`);
  check(sd.open && sd.q === 'draf belum dikirim' && !(await page.evaluate(() => LOG.calls.length)), 'silence keeps a typed draft in the box, unsent: ' + JSON.stringify(sd));
  check(!page.errs.length, 'no console errors (Safari quirks): ' + page.errs);
  await page.close();

  // insecure origin (a LAN IP): no mic even with SpeechRecognition
  page = await open('?voice=1', undefined, 'http://asisten.test');
  check(await S(page, `return getComputedStyle(r.getElementById('mic')).display === 'none'`), 'mic hidden on an insecure origin');
  await page.keyboard.press('AltRight');
  check(await S(page, `return r.querySelector('.panel').classList.contains('open') && r.activeElement === r.getElementById('q')`), 'without speech input the tap opens the chat to type');
  await page.close();

  // BPT Live: the chat stays bottom-right there too (the twin moves its own panels left); phone width: the panel fits
  page = await open();
  await page.evaluate(() => document.body.setAttribute('data-route', 'bpt-live'));
  await page.locator('#fab').click();
  const live = await page.evaluate(() => { const h = document.getElementById('bpt-asisten'); const p = h.shadowRoot.querySelector('.panel').getBoundingClientRect(); return [getComputedStyle(h).right, Math.round(innerWidth - p.right)]; });
  check(live[0] === '20px' && live[1] === 20, 'BPT Live: button and panel stay on the right: ' + live);
  await page.close();
  page = await open('', {width: 390, height: 844});
  await page.locator('#fab').click();
  const ph = await S(page, `const b = r.querySelector('.panel').getBoundingClientRect(); return [Math.round(b.left), Math.round(b.right), Math.round(b.top)]`);
  check(ph[0] === 12 && ph[1] === 378 && ph[2] >= 0, 'phone: panel fits the screen: ' + ph);
  await page.screenshot({path: OUT + 'asisten_phone.jpg', type: 'jpeg', quality: 85});
  await page.close();
} finally { await browser.close(); }
console.log(fails.length ? 'FAIL\n- ' + fails.join('\n- ') : 'asistentest ok');
process.exitCode = fails.length ? 1 : 0;
