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
  assert.deepEqual(errors, []);
  console.log("Delayed, unavailable and retried settlement history and travel bands passed.");
} finally {
  await browser.close();
}
