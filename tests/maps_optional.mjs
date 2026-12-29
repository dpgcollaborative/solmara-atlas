// Run against the public folder with the same Playwright installation as maps_public.
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const root = pathToFileURL(resolve(process.argv[2])).href;
const browser = await chromium.launch({ channel: "chromium" });
try {
  const page = await browser.newPage({
    offline: true,
    viewport: { width: 393, height: 677 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true,
    reducedMotion: "reduce",
  });
  const errors = [],
    files = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("requestfailed", (r) => errors.push(r.url()));
  page.on("request", (r) => files.push(new URL(r.url()).pathname.split("/").pop()));
  page.setDefaultTimeout(7500);
  await page.addInitScript(() => {
    const append = Element.prototype.appendChild;
    Element.prototype.appendChild = function (node) {
      if (node.src?.includes?.("ST-0516") && !window.released) {
        (window.held ||= []).push(() => append.call(this, node));
        return node;
      }
      return append.call(this, node);
    };
  });
  const ready = async () => {
    await page.locator("body[data-ready=true]").waitFor();
    assert.deepEqual(errors, []);
  };
  await page.goto(root + "#marindi/1", { waitUntil: "domcontentloaded" });
  await page.waitForFunction(() => window.held?.length);
  assert.match(await page.locator("body").getAttribute("data-towns"), /ST-0516/);
  await page.evaluate(() => {
    window.released = true;
    for (const f of window.held) f();
  });
  await ready();
  assert.ok(files.includes("ST-0516-base.js") && !files.includes("ST-0516.js"), files.join(","));
  assert.ok(!files.some((s) => s === "history.js"));
  await page.goto(root + "#explore/1");
  await page.locator(".choice [data-layer=climate]").tap();
  await page.waitForFunction(() => document.body.dataset.climate === "climate-history");
  await ready();
  await page.locator("#climate-month").selectOption("1");
  await page.locator("#climate-year").press("Home");
  await page.waitForFunction(() => location.hash.includes("year=1981"));
  assert.equal(await page.locator("#climateValue").innerText(), "135.0 mm");
  await page.locator("#climate-year").press("End");
  assert.ok(!page.url().includes("year=1981"));
  await page.locator("#climate-climate").selectOption("projection");
  await page.waitForFunction(() => document.body.dataset.climate === "climate-projection");
  await page.locator("#climate-metric").selectOption("temperature");
  await page.locator("#climate-contrast").selectOption("change");
  await ready();
  assert.match(page.url(), /contrast=change/);
  const target = page.url();
  await page.reload();
  await ready();
  assert.equal(page.url(), target);
  await page.locator("#climate-climate").selectOption("coast");
  await page.waitForFunction(() => document.body.dataset.climate === "climate-coast");
  await page.locator("#findIcon").tap();
  await page.locator("#search").fill("Navaro");
  await page.locator('#results [data-pick="ST-0649"]').first().tap();
  await ready();
  assert.equal(await page.locator("#climateValue").innerText(), "8,113");
  await page.setViewportSize({ width: 340, height: 640 });
  await ready();
  assert.ok(
    await page.evaluate(
      () => document.querySelector("#body").scrollWidth <= document.querySelector("#body").clientWidth + 1
    )
  );
  await page.setViewportSize({ width: 393, height: 677 });
  for (const [view, query, key] of [
    ["history", "year=1981&month=1", "history"],
    ["normals", "metric=temperature", "history"],
    ["projection", "metric=dry&horizon=2080", "projection"],
    ["coast", "sea=200", "coast"],
    ["storm", "metric=hospital", "storm"],
    ["storm", "metric=crossings", "storm"],
    ["storm", "metric=runoff&storm=0", "storm"],
  ]) {
    await page.goto(root + "#explore/1?layer=climate&climate=" + view + "&" + query);
    await page.waitForFunction((k) => document.body.dataset.climate === "climate-" + k, key);
    await ready();
    assert.equal(await page.locator("body").getAttribute("data-theme"), "climate");
    assert.ok(
      await page.evaluate(
        () =>
          document.documentElement.scrollWidth <= innerWidth &&
          document.querySelector("#body").scrollWidth <= document.querySelector("#body").clientWidth + 1
      ),
      view
    );
    console.log(view, page.url().split("#").at(-1), await page.locator("#climateValue").innerText());
    if (process.argv[3])
      await page.screenshot({
        path: resolve(process.argv[3], view + "-" + query.split("&")[0] + ".png"),
        scale: "css",
      });
  }
  assert.deepEqual(errors, []);
  // A missing window should leave an explicit
  // retry, never a permanent loading badge or uncontrolled request loop.
  const recovery = await browser.newPage({ offline: true, reducedMotion: "reduce" });
  recovery.setDefaultTimeout(5000);
  await recovery.addInitScript(() => {
    const append = Element.prototype.appendChild;
    window.rejected = [];
    Element.prototype.appendChild = function (node) {
      if (window.offlineProbe !== false && node.src?.includes?.("ST-0516")) {
        window.rejected.push(node.src);
        queueMicrotask(() => node.onerror());
        return node;
      }
      return append.call(this, node);
    };
  });
  await recovery.goto(root + "#marindi/1");
  await recovery.locator("#retryStreet").waitFor();
  assert.ok(await recovery.locator("#streetLoading").isHidden());
  const attempts = await recovery.evaluate(() => window.rejected.length);
  assert.ok(attempts >= 1);
  assert.ok(
    !(await recovery.evaluate(() => window.rejected.some((u) => u.includes("/ST-0516.js")))),
    "A failed tile must not request the entire city"
  );
  await recovery.locator("button[data-base=terrain]").click();
  await recovery.waitForTimeout(100);
  assert.equal(await recovery.evaluate(() => window.rejected.length), attempts);
  await recovery.evaluate(() => (window.offlineProbe = false));
  await recovery.locator("#retryStreet").click();
  await recovery.locator("body[data-ready=true][data-detail=true]").waitFor();
  assert.ok(await recovery.locator("#retryStreet").isHidden());
  await recovery.close();
} finally {
  await browser.close();
}
