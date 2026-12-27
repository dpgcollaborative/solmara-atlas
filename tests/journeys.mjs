// Exercise the same file a facilitator can carry into an offline meeting.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { pathToFileURL } from 'node:url';

const url = process.argv[2] ? pathToFileURL(process.argv[2]) : new URL('../journeys/index.html', import.meta.url);
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT || 'playwright');
const browser = await chromium.launch({ executablePath: process.env.SOLMARA_CHROMIUM });
try {
  const page = await browser.newPage({ offline: true, acceptDownloads: true });
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on('pageerror', e => errors.push(e.message));
  page.on('console', msg => { if (msg.type() === 'error') errors.push(msg.text()); });
  page.on('request', req => { if (!req.url().startsWith('file:')) errors.push(req.url()); });
  const open = async hash => {
    await page.goto(url.href + '#' + hash);
    await page.locator('#decision').waitFor();
  };
  const current = async path => {
    await page.waitForFunction(p => document.getElementById('decision')?.dataset.path === p, path);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), path);
  };
  const choose = async key => {
    const path = await page.locator('#decision').getAttribute('data-path');
    await page.locator('[data-go="' + key + '"]').click();
    await current(path + '/' + key);
  };
  const receipt = async () => {
    const download = page.waitForEvent('download');
    await page.locator('#save').click();
    const file = await download;
    assert.equal(await file.failure(), null);
    return JSON.parse(await readFile(await file.path(), 'utf8'));
  };
  await open('nela');
  await current('nela');
  assert.equal(await page.locator('[data-event~="E-012"][data-event~="E-159"]').count(), 1);
  await choose('missing');
  const partial = await receipt();
  assert.equal(partial.xsl, 0);
  assert.equal(partial.simulation, true);
  assert.deepEqual(partial.trail.map(s => s.id), ['start', 'missing']);
  assert.doesNotMatch(JSON.stringify(partial), /vaccin|D-0516|Halvi|credited/i);
  await choose('confirm');
  await choose('authorize');
  await choose('trace');
  await page.reload();
  await current('nela/missing/confirm/authorize/trace');
  await choose('credited');
  assert.equal((await receipt()).xsl, 600);
  await page.locator('#back').click();
  await current('nela/missing/confirm/authorize/trace');
  await page.locator('#reset').click();
  await current('nela');
  await choose('refuse');
  await choose('uphold');
  assert.equal((await receipt()).xsl, 0);
  await page.locator('[href="#halvi"]').first().click();
  await current('halvi');
  await choose('cancelled');
  assert.equal((await receipt()).xsl, 0);
  await choose('rebook');
  await choose('collected');
  assert.equal((await receipt()).xsl, 1600);
  await page.emulateMedia({ media: 'print' });
  assert.equal(await page.locator('#notice').isVisible(), true);
  assert.equal(await page.locator('#reset').isVisible(), false);
  assert.match(await page.locator('body').innerText(), /Halvi Tellen/);
  await page.emulateMedia({ media: 'screen' });
  for (const width of [320, 390, 768, 1280]) {
    await page.setViewportSize({ width, height: 810 });
    for (const path of ['nela', 'halvi', 'orra']) {
      await open(path);
      await current(path);
      await page.locator('#sources summary').click();
      await current(path);
    }
    await choose('dispute');
    await choose('revisit');
    await choose('issued');
    await choose('redeemed');
    const result = await receipt();
    assert.equal(result.packs, 1);
    assert.equal(result.xsl, 0);
    assert.equal(await page.locator('[data-go]').count(), 0);
  }
  for (const bad of ['nela/credited', 'orra/verify/issued/redeemed/redeemed', '%', 'start']) {
    await open(bad);
    await page.locator('#warning').waitFor();
    await current('nela');
    assert.equal((await receipt()).xsl, 0);
    await page.locator('#reset').click();
    await current('nela');
    await page.locator('#warning').waitFor({ state:'hidden' });
  }
  const { cases } = JSON.parse(await page.locator('#data').textContent());
  // Real downloads above cover the file handoff. For exhaustive path checks
  // inspect the generated Blob in place, avoiding browser download throttling.
  await page.evaluate(() => {
    URL.createObjectURL = blob => {
      window.savedRecord = blob.text();
      return 'blob:test';
    };
    HTMLAnchorElement.prototype.click = () => {};
  });
  let endings = 0;
  async function visit(key, id = 'start', path = key, trail = []) {
    const step = cases[key].steps[id];
    const visited = [...trail, id];
    const choices = Object.keys(step.next);
    if (!choices.length) {
      await open(path);
      await current(path);
      const result = await page.evaluate(async () => {
        window.savedRecord = null;
        document.getElementById('save').click();
        return JSON.parse(await window.savedRecord);
      });
      assert.equal(result.complete, true);
      assert.equal(result.path, path);
      assert.equal(result.xsl, id === 'credited' ? 600 : id === 'collected' ? 1600 : 0);
      assert.equal(result.packs, id === 'redeemed' ? 1 : 0);
      assert.deepEqual(result.trail.map(s => s.id), visited);
      assert.deepEqual(result.events, cases[key].history.flatMap(m => m.ids));
      assert.equal(result.reference, cases[key].reference);
      assert.equal(await page.locator('#message').innerText(), step.notice);
      endings++;
    }
    for (const next of choices) await visit(key, next, path + '/' + next, visited);
  }
  for (const key of Object.keys(cases)) await visit(key);
  assert.deepEqual(errors, []);
  console.log('Offline journeys passed.', endings, 'paths, recovery, invalid links, print, downloads and four widths.');
} finally {
  await browser.close();
}
