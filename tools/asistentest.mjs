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
const exe = process.env.HOME + '/Library/Caches/ms-playwright/chromium-1228/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing';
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

  // chat flow on a secure origin without speech support: mic hidden
  page = await open();
  const host = await page.evaluate(() => { const s = getComputedStyle(document.getElementById('bpt-asisten')); return [s.position, s.right, s.bottom, s.zIndex]; });
  check(host.join() === 'fixed,20px,32px,1030', 'host fixed bottom-right (32px up) z 1030: ' + host);
  check((await S(page, `return r.querySelector('.kb').textContent`)) === ' · Alt+J untuk bicara', 'Windows/Linux shows Alt+J');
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
  const prog = await S(page, `return r.getElementById('prog').textContent`);
  check(prog === 'Mencari di Retest Tabung…', 'progress follows only this request: ' + prog);
  await idle(page);
  const first = await S(page, `const m = r.querySelectorAll('.msg'); return {user: m[1].innerHTML, bot: m[2].querySelector('table') && m[2].querySelector('td[style]').style.textAlign, prog: r.getElementById('prog').textContent}`);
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
  check(calls.length === 3 && calls.every(c => c.method === 'bpt.asisten.tanya' && c.type === 'POST'), 'three POST calls to bpt.asisten.tanya');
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

  // camera moves: the panel opens BPT Live from another page, waits for the twin, then runs the moves in order
  await page.locator('#q').fill('tunjukkan stasiun 5 lalu zoom');
  await page.keyboard.press('Enter');
  await idle(page, 6);
  await page.waitForFunction(() => LOG.twin.length === 2, null, {timeout: 6000}).catch(() => {});
  const tw = await page.evaluate(() => ({routes: LOG.routes, twin: LOG.twin}));
  check(tw.routes.join() === 'bpt-live' && JSON.stringify(tw.twin) === '[{"aksi":"stasiun","stasiun":5},{"aksi":"zoom_masuk","kali":2}]',
    'camera moves open BPT Live and run in order: ' + JSON.stringify(tw));

  // new conversation, close
  await S(page, `r.getElementById('baru').click()`);
  await page.locator('#q').fill('lagi');
  await page.keyboard.press('Enter');
  await idle(page, 7);
  check((await page.evaluate(() => LOG.calls.at(-1).roles)) === 'user', 'Percakapan baru clears the history');
  await S(page, `r.getElementById('tutup').click()`);
  check(!(await S(page, `return r.querySelector('.panel').classList.contains('open')`)), 'close hides the panel');
  check(!page.errs.length, 'no console errors (chat): ' + page.errs);
  await page.close();

  // voice: Alt+J listens with the chat closed (the button and a pill show it), the final transcript is sent,
  // the chat opens with the answer and it is spoken; mute silences it
  page = await open('?voice=1&mac=1');
  check((await S(page, `return r.querySelector('.kb').textContent + '|' + r.getElementById('fab').title`)) === ' · ⌥+J untuk bicara|Asisten BPT · ⌥+J untuk bicara', 'a Mac shows ⌥+J');
  check(!(await S(page, `return getComputedStyle(r.getElementById('mic')).display === 'none'`)), 'mic shown with SpeechRecognition on a secure origin');
  const closed = `const p = r.getElementById('pill'); return {open: r.querySelector('.panel').classList.contains('open'), on: r.getElementById('fab').classList.contains('on'), pill: getComputedStyle(p).display === 'none' ? '' : p.textContent}`;
  await page.keyboard.press('Alt+KeyJ');
  const v0 = await S(page, closed);
  check(!v0.open && v0.on && v0.pill === 'Mendengarkan…', 'Alt+J listens with the chat closed: ' + JSON.stringify(v0));
  await page.waitForTimeout(350);
  const v1 = await S(page, closed);
  check(!v1.open && !v1.on && v1.pill === 'Mencari di Retest Tabung…', 'the pill follows the request, chat still closed: ' + JSON.stringify(v1));
  await page.screenshot({path: OUT + 'asisten_voice.jpg', type: 'jpeg', quality: 85, clip: {x: 1040, y: 760, width: 400, height: 100}});
  await idle(page, 1);
  const v2 = await S(page, closed);
  const vl = await S(page, `return [...r.querySelectorAll('.msg')].map(m => m.className.replace('msg ', '')).join()`);
  check(v2.open && !v2.on && v2.pill === '' && vl === 'u,b', 'the chat opens with the question and answer: ' + JSON.stringify(v2) + ' ' + vl);
  const v = await page.evaluate(() => ({rec: LOG.recStarted, last: LOG.calls.at(-1)?.last, spoken: LOG.spoken, keys: LOG.keysAtWindow}));
  check(v.rec === 1 && v.last === 'berapa tabung hari ini', 'Alt+J listens and sends the transcript: ' + JSON.stringify(v));
  check(v.spoken[0] === '1.452 tabung diretest, 28 afkir.|id-ID', 'voice question answered aloud in id-ID');
  check(!v.keys.includes('j') && !v.keys.includes('∆'), 'Alt+J does not reach Frappe’s Alt shortcuts');
  await S(page, `r.getElementById('mute').click()`);
  await S(page, `r.getElementById('mic').click()`);
  await idle(page, 2);
  check((await page.evaluate(() => [LOG.spoken.length, localStorage.getItem('bpt-asisten-senyap')])).join() === '1,1', 'mute silences the next answer and is remembered');
  check(!page.errs.length, 'no console errors (voice): ' + page.errs);
  await page.close();

  // Safari quirks: an error with no "end" must not leave the mic stuck; a result never marked final is shown, not lost
  page = await open('?voice=1&sr=error');
  await page.keyboard.press('Alt+KeyJ');
  await page.waitForTimeout(250);
  const se = await S(page, `return {open: r.querySelector('.panel').classList.contains('open'), on: r.getElementById('fab').classList.contains('on'), prog: r.getElementById('prog').textContent}`);
  check(se.open && !se.on && se.prog.includes('Siri atau Dikte'), 'Safari service error: chat opens with the Siri/Dikte hint, mic reset: ' + JSON.stringify(se));
  await page.keyboard.press('Alt+KeyJ');
  check((await page.evaluate(() => LOG.recStarted)) === 2, 'after an error with no end, Alt+J listens again');
  await page.close();
  page = await open('?voice=1&sr=nofinal');
  await page.keyboard.press('Alt+KeyJ');
  await page.waitForTimeout(250);
  const sn = await S(page, `return {open: r.querySelector('.panel').classList.contains('open'), q: r.getElementById('q').value}`);
  check(sn.open && sn.q === 'berapa tabung hari ini' && !(await page.evaluate(() => LOG.calls.length)), 'a result never marked final opens the chat with the words, unsent: ' + JSON.stringify(sn));
  check(!page.errs.length, 'no console errors (Safari quirks): ' + page.errs);
  await page.close();

  // insecure origin (a LAN IP): no mic even with SpeechRecognition
  page = await open('?voice=1', undefined, 'http://asisten.test');
  check(await S(page, `return getComputedStyle(r.getElementById('mic')).display === 'none'`), 'mic hidden on an insecure origin');
  await page.keyboard.press('Alt+KeyJ');
  check(await S(page, `return r.querySelector('.panel').classList.contains('open') && r.activeElement === r.getElementById('q')`), 'without speech input Alt+J opens the chat to type');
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
