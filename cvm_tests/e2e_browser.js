// Browser E2E (Chromium/Playwright) against the real FastAPI server. Run: node cvm_tests/e2e_browser.js
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const assert = require('assert');
const path = require('path');
const ROOT = path.resolve(__dirname, '..'), BASE = 'http://127.0.0.1:8765';
const sleep = ms => new Promise(r => setTimeout(r, ms));
const results = [];
const T = async (name, fn) => { try { await fn(); results.push(['PASS', name]); } catch (e) { results.push(['FAIL', name + ' :: ' + e.message.split('\n')[0]]); } };
const status = pg => pg.innerText('#status');

(async () => {
  const srv = spawn('python3', ['-m', 'uvicorn', 'cvm_backend.api:app', '--port', '8765', '--log-level', 'warning'], { cwd: ROOT, stdio: 'inherit' });
  try {
    for (let i = 0; i < 50; i++) { try { await fetch(BASE + '/health'); break; } catch { await sleep(200); } }
    const b = await chromium.launch(); const ctx = await b.newContext({ viewport: { width: 412, height: 800 } }); const pg = await ctx.newPage();
    const errors = []; pg.on('pageerror', e => errors.push(e.message));

    await T('builder: load, select, assemble in dependency order', async () => {
      await pg.goto(BASE + '/'); await pg.waitForSelector('input[type=checkbox]');
      assert.equal(await status(pg), 'LOADED'); assert.equal(await pg.locator('input[type=checkbox]').count(), 10);
      assert.ok(await pg.isDisabled('#go')); await pg.check("[data-id='MOD-07']"); await pg.click('#go');
      await pg.waitForFunction(() => document.getElementById('status').textContent.startsWith('ASSEMBLED'));
      const o = await pg.innerText('#order'); assert.ok(o.indexOf('MOD-01') < o.indexOf('MOD-07'));
      await pg.screenshot({ path: (process.env.SHOT || '/tmp/') + 'builder.png' });
    });

    await T('ledger: browser-side WebCrypto verifies inclusion + consistency; forged root rejected', async () => {
      await pg.goto(BASE + '/ledger');
      for (const t of ['a', 'b', 'c', 'd', 'e', 'f', 'g']) { await pg.fill('#txt', t); await pg.click('#add'); await pg.waitForFunction(n => document.getElementById('head').textContent.includes('size=' + n), [t.charCodeAt(0) - 96]); }
      assert.ok((await pg.innerText('#cons')).startsWith('append-only OK 6→7'), await pg.innerText('#cons'));
      for (let i = 0; i < 7; i++) { await pg.fill('#idx', String(i)); await pg.click('#vi'); await pg.waitForFunction(i => document.getElementById('inc').textContent.includes('VERIFIED #' + i), i); }
      await pg.fill('#idx', '3'); await pg.click('#vf'); await pg.waitForFunction(() => document.getElementById('inc').textContent.includes('REJECTED'));
      await pg.screenshot({ path: (process.env.SHOT || '/tmp/') + 'ledger.png' });
    });

    await T('ledger: browser verdicts agree with Python verifier (cross-implementation)', async () => {
      const j = await (await fetch(BASE + '/ledger/inclusion/4')).json();
      const py = require('child_process').spawnSync('python3', ['-c', `
import sys,json; sys.path.insert(0,'.')
from cvm_backend import merkle
j=json.loads(sys.stdin.read())
print(merkle.verify_inclusion(j['leaf'].encode(),j['index'],j['size'],[bytes.fromhex(p) for p in j['proof']],bytes.fromhex(j['root'])))`], { cwd: ROOT, input: JSON.stringify(j) });
      assert.equal(py.stdout.toString().trim(), 'True');
    });

    await T('pet-mirror: typo repaired (ACT), original preserved', async () => {
      await pg.goto(BASE + '/petmirror'); await pg.click('#run'); await pg.waitForFunction(() => document.getElementById('dec').textContent === 'ACT');
      assert.ok((await pg.innerText('#interp')).includes('조선함 실행해')); assert.ok((await pg.innerText('#raw')).includes('조선암 실행해'));
    });
    await T('recombination: PET-Mirror decision is committed to ledger and verified by the browser; tampering detected', async () => {
      await pg.goto(BASE + '/petmirror'); await pg.click('#run'); await pg.waitForFunction(() => document.getElementById('dec').textContent === 'ACT');
      await pg.click('#aud'); await pg.waitForFunction(() => document.getElementById('audres').textContent.includes('OK'));
      // a server that rewrote history would fail: tamper the displayed decision client-side and re-verify
      await pg.evaluate(() => { last.decision = 'PASS_THROUGH'; });
      await pg.click('#aud'); await pg.waitForFunction(() => document.getElementById('audres').textContent.includes('실패'));
    });
    await T('pet-mirror: no context -> VERIFY, user confirms, next time learned', async () => {
      await pg.fill('#terms', '시골길'); await pg.fill('#recent', ''); await pg.fill('#txt', '씨고리 열어');
      await pg.click('#run'); await pg.waitForFunction(() => !['', '…'].includes(document.getElementById('dec').textContent));
      const first = await pg.innerText('#dec'); assert.notEqual(first, 'ACT');
      if (first === 'VERIFY') await pg.click('#yes'); else { assert.equal(first, 'ASK'); await pg.click('.pick >> nth=0'); }
      await pg.waitForFunction(() => document.getElementById('raw').textContent.startsWith('학습 저장'));
      for (let i = 0; i < 2; i++) await fetch(BASE + '/petmirror/feedback', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify({ heard: '씨고리', meant: '시골길', correct: true }) });
      await pg.click('#run'); await pg.waitForFunction(() => document.getElementById('interp').textContent.includes('learned'));
      assert.ok((await pg.innerText('#interp')).includes('시골길 열어'));
    });
    await T('pet-mirror: unrelated sentence is never forced (no ACT)', async () => {
      await pg.fill('#terms', '조선함,시골길'); await pg.fill('#txt', '삼천분 사생하는가'); await pg.click('#run');
      await pg.waitForFunction(() => !['', '…'].includes(document.getElementById('dec').textContent));
      assert.notEqual(await pg.innerText('#dec'), 'ACT');
    });
    await T('pet-mirror: Web Speech API feature-detected in this Chromium', async () => {
      const has = await pg.evaluate(() => !!(window.SpeechRecognition || window.webkitSpeechRecognition));
      const disabled = await pg.isDisabled('#mic'); assert.equal(disabled, !has);   // UI matches capability (recognition itself: UNVERIFIED)
      results.push(['INFO', `SpeechRecognition API present: ${has} (actual recognition needs mic + speech service: not tested)`]);
    });

    await T('pwa: manifest valid, icons served, service worker active', async () => {
      await pg.goto(BASE + '/'); await pg.evaluate(() => navigator.serviceWorker.ready);
      const m = await (await fetch(BASE + '/manifest.json')).json();
      assert.equal(m.display, 'standalone'); assert.ok(m.icons.some(i => i.sizes === '512x512') && m.icons.some(i => i.sizes === '192x192'));
      for (const i of m.icons) { const r = await fetch(BASE + i.src); assert.equal(r.headers.get('content-type'), 'image/png'); }
      assert.ok(await pg.evaluate(() => !!navigator.serviceWorker.controller) || (await pg.reload(), await pg.evaluate(() => !!navigator.serviceWorker.controller)));
    });
    await T('pwa: offline => shell loads, API data NOT faked (fail-closed ERROR)', async () => {
      await pg.goto(BASE + '/'); await pg.evaluate(() => navigator.serviceWorker.ready);
      await ctx.setOffline(true); await pg.goto(BASE + '/');
      await pg.waitForFunction(() => document.getElementById('status').textContent.startsWith('ERROR'));
      assert.equal(await pg.locator('input[type=checkbox]').count(), 0); await ctx.setOffline(false);
    });
    await T('generate endpoint is fail-closed (BLOCKED, no provider)', async () => {
      assert.equal((await fetch(BASE + '/generate', { method: 'POST' })).status, 503);
    });
    await T('no JS page errors', async () => assert.deepEqual(errors, []));
    await b.close();
  } finally { srv.kill(); }
  for (const [s, n] of results) console.log(s.padEnd(5), n);
  process.exit(results.some(r => r[0] === 'FAIL') ? 1 : 0);
})();
