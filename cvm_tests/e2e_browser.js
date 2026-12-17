// Browser E2E (Chromium/Playwright) against the real FastAPI server. Run: node cvm_tests/e2e_browser.js
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const assert = require('assert');
const path = require('path');
const ROOT = path.resolve(__dirname, '..');
const sleep = ms => new Promise(r => setTimeout(r, ms));
(async () => {
  const srv = spawn('python3', ['-m', 'uvicorn', 'cvm_backend.api:app', '--port', '8765', '--log-level', 'warning'], { cwd: ROOT, stdio: 'inherit' });
  try {
    for (let i = 0; i < 50; i++) { try { await fetch('http://127.0.0.1:8765/health'); break; } catch { await sleep(200); } }
    const b = await chromium.launch(); const pg = await b.newPage({ viewport: { width: 412, height: 800 } });
    await pg.goto('http://127.0.0.1:8765/');
    await pg.waitForSelector('input[type=checkbox]');
    assert.equal(await pg.innerText('#status'), 'LOADED');
    assert.equal(await pg.locator('input[type=checkbox]').count(), 10);
    assert.ok(await pg.isDisabled('#go'));
    await pg.check("[data-id='MOD-07']"); assert.ok(!(await pg.isDisabled('#go')));
    await pg.click('#go');
    await pg.waitForFunction(() => document.getElementById('status').textContent.startsWith('ASSEMBLED'));
    const order = await pg.innerText('#order'); console.log('UI:', order, '|', await pg.innerText('#status'));
    assert.ok(order.indexOf('MOD-01') < order.indexOf('MOD-07'));
    await pg.screenshot({ path: process.env.SHOT || '/tmp/cvm.png' });
    await pg.route('**/modules', r => r.abort());      // fail-closed: API unreachable -> ERROR, no fake data
    await pg.reload(); await pg.waitForFunction(() => document.getElementById('status').textContent.startsWith('ERROR'));
    console.log('UI offline:', await pg.innerText('#status')); await b.close();
    console.log('E2E PASS');
  } finally { srv.kill(); }
})().catch(e => { console.error('E2E FAIL', e); process.exit(1); });
