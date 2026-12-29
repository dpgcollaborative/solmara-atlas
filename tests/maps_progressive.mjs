// Keep aggregate evidence visible until its finer map has actually arrived.
import assert from "node:assert/strict";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const [entry, shots] = process.argv.slice(2);
const url = pathToFileURL(resolve(entry)).href;
const browser = await chromium.launch({ channel: "chromium" });
try {
  const page = await browser.newPage({
    offline: true,
    viewport: { width: 1340, height: 844 },
    reducedMotion: "reduce",
  });
  page.setDefaultTimeout(5500);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (["warning", "error"].includes(m.type())) errors.push(m.text());
  });
  const shot = async (name) => {
    if (shots) await page.screenshot({ path: resolve(shots, name + ".png") });
  };
  await page.addInitScript(() => {
    const append = Element.prototype.appendChild;
    Element.prototype.appendChild = function (node) {
      if (!window.allowed && /(sites-0402|detail-access)\.js/.test(node.src || "")) {
        window.rejectTile = () => node.onerror();
        return node;
      }
      return append.call(this, node);
    };
  });
  const urban = "#explore/1?layer=history&topic=urban&at=1979&pick=ST-0649";
  for (const [hash, loading] of [
    [urban, "Loading site locations"],
    ["#explore/1?layer=access&view=times", "Loading travel times"],
  ]) {
    await page.goto("about:blank");
    await page.goto(url + hash);
    await page.waitForFunction(() => !!window.rejectTile);
    const badge = page.locator("#streetLoading"),
      retry = page.locator("#retryStreet");
    assert.ok(await badge.isVisible(), loading);
    assert.ok((await badge.textContent()).startsWith(loading));
    assert.equal(await page.locator("body").getAttribute("data-ready"), "false");
    if (hash === urban) assert.match(await page.innerText("#historyKey"), /circles/i);
    await page.evaluate(() => window.rejectTile());
    await retry.waitFor();
    assert.ok(await badge.isHidden());
    if (hash === urban) assert.doesNotMatch(await page.innerText("#historyKey"), /New since/i);
    await page.evaluate(() => (window.allowed = true));
    await retry.click();
    await page.waitForSelector("body[data-ready=true][data-refined=true]");
    assert.ok(await retry.isHidden());
    if (hash === urban) {
      assert.match(await page.innerText("#historyKey"), /New since 1949/i);
      await shot("navaro1979");
      for (const [key, year] of [
        ["Home", 1949],
        ["End", 2026],
      ]) {
        await page.press("#historyYear", key);
        await page.locator("#historyYear").blur();
        await page.waitForSelector("body[data-ready=true][data-refined=true]");
        const keyText = await page.innerText("#historyKey");
        assert.match(keyText, year === 1949 ? /Inferred site/i : /New since 2014/i);
        await shot("navaro" + year);
      }
      await page.setViewportSize({ width: 390, height: 844 });
      await page.waitForTimeout(300);
      await page.goto(url + urban);
      await page.locator("body[data-ready=true][data-refined=true]").waitFor();
      assert.match(await page.innerText("#historyKey"), /New since 1949/i);
      await shot("growth-phone");
    }
  }
  // A direct link frames the country before the timeline arrives. The expanded
  // sheet must leave as much of the map visible as the loading state did.
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => {
    const append = Element.prototype.appendChild;
    Element.prototype.appendChild = function (node) {
      if (!window.failTimeline && node.src?.includes?.("/history/timeline.js")) {
        window.failTimeline = () => node.onerror();
        return node;
      }
      return append.call(this, node);
    };
  });
  await page.goto("about:blank");
  await page.goto(url + "#explore/1?layer=history&at=2007");
  await page.waitForFunction(() => !!window.failTimeline);
  const panelTop = () => page.locator("#panel").evaluate((el) => el.getBoundingClientRect().top);
  const loadingTop = await panelTop();
  await page.evaluate(() => window.failTimeline());
  await page.locator("#historyRetry").waitFor();
  assert.equal(await panelTop(), loadingTop, "Timeline error changed the visible map");
  await page.locator("#historyRetry").click();
  await page.locator("#historyYear").waitFor();
  await page.locator("body[data-ready=true]").waitFor();
  assert.equal(await panelTop(), loadingTop, "Timeline covered the south of the country after loading");
  const pixels = () => page.locator("#surface").evaluate((c) => c.toDataURL());
  const firstView = await pixels();
  await page.locator("#country").click();
  await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));
  assert.ok((await pixels()) === firstView, "Opening history should already frame the whole country");
  // Let the viewport grow from a short phone. A bounds correction at the old
  // zoom must not keep panning after Maps has fitted the new viewport.
  for (const [width, height] of [
    [340, 640],
    [390, 844],
  ]) {
    await page.setViewportSize({ width, height });
    await page.waitForFunction((w) => document.querySelector("#surface").width === w, width);
    await page.waitForTimeout(500);
  }
  assert.ok((await pixels()) === firstView, "Resizing the phone moved the timeline behind the panel");
  assert.deepEqual(errors, []);
  console.log("Delayed, unavailable and retried settlement history and travel bands passed.");
} finally {
  await browser.close();
}
