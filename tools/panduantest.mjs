// Panduan's engine and its missions' rules without a server (Abel 2026-12-26): panduantest.html stands in for Desk, with pages
// that draw late. Checks at 1280 and 390 px, light and dark: nothing of a lesson shows before its page has loaded and drawn; the
// card stands in the window, off the light; a press works only on the lit part (also in a shadow root and in an open form);
// keys do not reach Desk; a missing optional part is skipped, a missing part ends in "Panduan terhenti"; the home card, the
// list, the sidebar link and the finished mark. Then every mission's data: unique ids, words, and no pressed button that writes.
// jQuery and Bootstrap come from the bench ($BPT_BENCH). Real screens: panduan_desk.mjs. Last line `panduantest: lulus`.
import {chromium} from 'playwright-core';
import {existsSync, mkdirSync} from 'fs';

const APP = new URL('../bpt/public/', import.meta.url).pathname, OUT = new URL('out/', import.meta.url).pathname;
const LIB = (process.env.BPT_BENCH || process.env.HOME + '/Desktop/bpt-bench') + '/apps/frappe/node_modules/';
const FILE = {'/jquery.js': LIB + 'jquery/dist/jquery.js', '/bootstrap.js': LIB + 'bootstrap/dist/js/bootstrap.bundle.js', '/bootstrap.css': LIB + 'bootstrap/dist/css/bootstrap.css'};
mkdirSync(OUT, {recursive: true});
const browser = await chromium.launch({executablePath: process.env.BPT_CHROME || undefined, headless: true});
const fails = [], check = (ok, what) => { if (!ok) { fails.push(what); console.log('GAGAL ' + what); } };
const kartu = (page, step, ms = 25000) => page.waitForFunction(s => { const k = document.querySelector('.bpt-tour-card'); return k?.dataset.shown === 'true' && (k.dataset.step || k.dataset.kind) === s; }, step, {timeout: ms})
  .then(() => true, async () => { check(false, `card ${step} never came (at ${await page.evaluate(() => { const k = document.querySelector('.bpt-tour-card'); return k && `${k.dataset.step || k.dataset.kind}, shown ${k.dataset.shown}`; })})`); throw new Error('stop'); });
const lanjut = page => page.click('.bpt-tour-card .utama');
const menyala = page => page.evaluate(() => { const r = document.querySelector('.bpt-tour-ring').getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; });

await Promise.all([[1280, 800, 0], [390, 844, 1]].map(async ([w, h, gelap]) => {
  const page = await (await browser.newContext({viewport: {width: w, height: h}, isMobile: w < 768, hasTouch: w < 768})).newPage();
  const errs = [];
  page.on('pageerror', e => errs.push(e.message));
  page.on('console', m => m.type() === 'error' && errs.push(m.text()));
  await page.route('http://panduan.test/**', r => { const p = new URL(r.request().url()).pathname;
    const f = p === '/' ? new URL('panduantest.html', import.meta.url).pathname : FILE[p] || APP + p.slice(1);
    return existsSync(f) ? r.fulfill({path: f}) : r.fulfill({status: 204}); });
  try {
    await page.goto('http://panduan.test/');
    await page.waitForFunction(() => window.SIAP, null, {timeout: 20000});
    if (gelap) await page.evaluate(() => { document.documentElement.dataset.theme = 'dark'; });
    // the engine on a mission of its own
    await page.evaluate(() => { window.HASIL = []; const M = { id: 'uji', group: 'x', title: 'Misi uji', about: '', done: 'Beres.', when: () => true, steps: () => [
      { id: 'atas', route: ['lain'], target: '.atas', title: 'Atas', body: 'Baca <b>ini</b>.' },
      { id: 'hilang', target: '.tidak-ada', optional: true, title: 'x', body: 'x' },
      [{ id: 'dalam', target: '.tuan >>> #dalam', act: 'tap', title: 'Di dalam', body: 'Tekan.' }, false],
      { id: 'bawah', target: '.bawah', act: 'tap', done: '.modal.show .dua', title: 'Bawah', body: 'Tekan.' },
      { id: 'form', target: '.modal.show .dua', title: 'Isian', body: 'Di dalam formulir.' },
      { id: 'tengah', title: 'Tanpa sorotan', body: 'Kartu di tengah.', leave: () => HASIL.push('leave') },
    ] }; const buka = m => run(m, {}, { following: null, onEnd: m => HASIL.push('end ' + m.id), onList: () => HASIL.push('list'), onOpen: buka }); window.MULAI = buka; buka(M); });
    await kartu(page, 'atas');
    await page.screenshot({path: `${OUT}panduantest_${w}_atas.jpg`, type: 'jpeg', quality: 85});
    await page.keyboard.press('Escape'); await page.keyboard.press('Control+s'); await page.keyboard.press('a');
    check(!(await page.evaluate(() => LOG.kunci.length)), `${w}: keys reached Desk`);
    await lanjut(page);
    await kartu(page, 'dalam');
    check(await page.evaluate(() => document.querySelector('.bpt-tour-head').textContent.includes('Langkah 2 dari 5')), `${w}: a step passed over is counted`);
    // a press beside the light reaches nothing
    await page.evaluate(() => { window.LUAR = 0; document.querySelector('.main-section').addEventListener('click', () => LUAR++); });
    await page.mouse.click(8, h - 8);
    check(!(await page.evaluate(() => LUAR)), `${w}: a press beside the light reached the page`);
    await page.mouse.click(...await menyala(page));
    await kartu(page, 'bawah');
    await page.screenshot({path: `${OUT}panduantest_${w}_bawah.jpg`, type: 'jpeg', quality: 85});
    await page.mouse.click(...await menyala(page));
    await kartu(page, 'form');
    await page.screenshot({path: `${OUT}panduantest_${w}_form.jpg`, type: 'jpeg', quality: 85});
    await lanjut(page);
    await kartu(page, 'tengah');
    await lanjut(page);
    await kartu(page, 'end');
    check(await page.evaluate(() => HASIL.join() === 'leave,end uji' && !document.querySelector('.modal.show')), `${w}: the end: ${await page.evaluate(() => HASIL.join())}`);
    check(!(await page.evaluate(() => LOG.tulis)), `${w}: an unlit button was pressed`);
    await lanjut(page);
    check(await page.evaluate(() => HASIL.at(-1) === 'list' && !document.querySelector('.bpt-tour')), `${w}: Daftar misi does not leave`);
    if (w > 768) { // a part that never comes
      await page.evaluate(() => MULAI({ id: 'buntu', title: 'Buntu', done: '', steps: () => [{ id: 'x', target: '.tidak-ada', title: 'x', body: 'x' }] }));
      await page.waitForTimeout(1500);
      check(await page.evaluate(() => !!document.querySelector('.bpt-tour.wait')), `${w}: the shade shows without its part`);
      await kartu(page, 'lost', 60000);
      await page.click('.bpt-tour-card .btn-default');
    }
    // the ways in, the list, and Kenalan from start to end
    await page.evaluate(() => frappe.set_route(''));
    await page.waitForSelector('.bpt-panduan-ajak');
    await page.screenshot({path: `${OUT}panduantest_${w}_depan.jpg`, type: 'jpeg', quality: 85});
    await page.click('.bpt-panduan-ajak .btn-primary');
    await kartu(page, 'halo');
    const jejak = [];
    for (let i = 0; i < 30; i++) {
      const k = await page.evaluate(() => { const c = document.querySelector('.bpt-tour-card'); return {id: c.dataset.step || c.dataset.kind, tekan: !!c.querySelector('.bpt-tour-ask')}; });
      jejak.push(k.id);
      if (k.id === 'end') break;
      if (k.tekan) await page.mouse.click(...await menyala(page)); else await lanjut(page);
      await page.waitForFunction(id => { const c = document.querySelector('.bpt-tour-card'); return c?.dataset.shown === 'true' && (c.dataset.step || c.dataset.kind) !== id; }, k.id, {timeout: 30000});
    }
    console.log(`${w}: kenalan: ${jejak.join(' ')}`);
    const harap = w > 768 ? 'halo kotak-BPT kotak-Laporan kotak-SPBE kotak-Developer asisten menu akun pulang panduan end' : 'halo kotak-BPT kotak-Laporan kotak-SPBE kotak-Developer asisten buka-menu menu akun pulang panduan end';
    check(jejak.join(' ') === harap, `${w}: kenalan went ${jejak.join(' ')}`);
    await page.click('.bpt-tour-acts .btn:first-child');
    await page.waitForSelector('.modal.show .bpt-panduan li[data-done] [data-misi="kenalan"]');
    await page.waitForTimeout(400);
    await page.screenshot({path: `${OUT}panduantest_${w}_daftar.jpg`, type: 'jpeg', quality: 85});
    await page.evaluate(() => { $('.modal.show').modal('hide'); return frappe.set_route(''); });
    await page.waitForSelector('.bpt-panduan-buka');
    check(!(await page.$('.bpt-panduan-ajak')), `${w}: the home card came back`);
    check(await page.evaluate(() => { document.querySelector('.bpt-panduan-link').click(); return !!document.querySelector('.bpt-panduan'); }), `${w}: the sidebar link opens nothing`);
    // the list's groups: the next mission's is open, the others open by a press or Enter, a practised one comes back open
    const buka = () => page.evaluate(() => [...document.querySelectorAll('.modal.show .bpt-panduan details')].map(d => d.querySelector('.grup').textContent + (d.open ? '+' : '-')).join());
    const punya = async fitur => {
      await page.waitForSelector('.modal.show .bpt-panduan');
      await page.waitForTimeout(400); // Bootstrap ignores a hide while the stand-in's dialog fades in
      await page.evaluate(() => $('.modal.show').modal('hide'));
      await page.waitForFunction(() => !document.querySelector('.modal.show, .modal-backdrop'));
      await page.evaluate(f => { localStorage.clear(); frappe.boot.bpt_fitur = f; frappe.boot.page_info = {'dasbor-proses': {}, 'bpt-live': {}, 'spbe-live': {}, 'laporan-spbe': {}}; bpt.panduan.open(); }, fitur);
      await page.waitForSelector('.modal.show .bpt-panduan');
      return buka();
    };
    const dua = await punya(['spbe_live', 'bpt_live', 'dasbor', 'laporan_spbe']);
    check(dua === 'Mulai dari sini+,SPBE-,BPT-', `${w}: groups at first ${dua}`);
    await page.click('.modal.show summary:has-text("BPT") >> nth=-1');
    await page.focus('.modal.show summary:has-text("SPBE")'); await page.keyboard.press('Enter');
    const semua = await buka();
    check(semua === 'Mulai dari sini+,SPBE+,BPT+', `${w}: groups after two presses ${semua}`);
    await page.screenshot({path: `${OUT}panduantest_${w}_grup.jpg`, type: 'jpeg', quality: 85});
    const satu = await punya(['spbe_live']);
    check(satu === 'Mulai dari sini+,SPBE+', `${w}: an account's only group ${satu}`);
    const bentrok = await page.evaluate(() => LOG.bentrok);
    check(!bentrok.length, `${w}: ${bentrok.join('; ')}`);
    // the missions' own data, with every feature and with none
    if (w > 768) for (const f of await page.evaluate(() => { const galat = [], ids = ALL.map(m => m.id);
      if (new Set(ids).size !== ids.length) galat.push('two missions share an id');
      for (const semua of [true, false]) for (const phone of [true, false]) { const c = { phone, page: () => semua, fitur: () => semua, role: () => semua, anyRole: () => semua, one: () => semua, menu: () => false };
        for (const m of ALL) { const s = m.steps(c).flat(Infinity).filter(Boolean), kata = [m.title, m.about, typeof m.done === 'function' ? m.done(c) : m.done, ...s.flatMap(x => [x.title, x.body])];
          if (semua && (!s.length || !s[0].route)) galat.push(m.id + ': does not open its page first');
          if (new Set(s.map(x => x.id)).size !== s.length) galat.push(m.id + ': two steps share an id');
          for (const k of kata) if (typeof k !== 'string' || !k || /—|\b(nggak|gak|ga|gua|lu|anda)\b/i.test(k) || /<(?!\/?b>)/.test(k)) galat.push(`${m.id}: words: ${k}`);
          for (const x of s) if (x.act === 'tap' && /^(Simpan|Kirim|Hapus|Unduh|Batalkan|Import|Submit)/.test(x.title)) galat.push(`${m.id}/${x.id}: presses ${x.title}`); } }
      return [...new Set(galat)]; })) check(false, f);
  } catch (e) {
    if (e.message !== 'stop') fails.push(`${w}: ${e.message.slice(0, 300)}`);
    await page.screenshot({path: `${OUT}panduantest_${w}_gagal.jpg`, type: 'jpeg', quality: 85});
  }
  check(!errs.length, `${w}: ${[...new Set(errs)].join(' | ')}`);
  await page.context().close();
}));
await browser.close();
if (fails.length) { console.log(fails.join('\n')); console.log('panduantest: gagal'); process.exit(1); }
console.log('panduantest: lulus');
