// Run from a complete checkout, a portable folder, or the one-file map.
import assert from "node:assert/strict";
import { accessSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { demoLinks } from "../maps/explore/entry.mjs";

const [file = "index.html", scope = "site", shots] = process.argv.slice(2);
const url = pathToFileURL(resolve(file));
const expected = demoLinks(scope);
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const browser = await chromium.launch({ channel: "chromium" });
const requests = [],
  errors = [];
try {
  const page = await browser.newPage({
    offline: true,
    reducedMotion: "reduce",
    viewport: { width: 1366, height: 850 },
  });
  page.setDefaultTimeout(5000);
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (["warning", "error"].includes(m.type())) errors.push(m.text());
  });
  page.on("requestfailed", (r) => errors.push(r.failure().errorText));
  page.on("request", (r) => {
    const u = new URL(r.url());
    if (!["file:", "data:", "blob:"].includes(u.protocol)) errors.push("Outside request");
    if (u.pathname.includes("/maps/tiles/")) requests.push(u.pathname.split("/").at(-1));
  });
  const capture = async (name) => {
    if (shots) await page.screenshot({ path: resolve(shots, name + ".png") });
  };
  await page.goto(url.href);
  await page.waitForSelector('body[data-ready="true"]');
  assert.deepEqual(requests, scope === "portable" ? [] : ["overview.js"]);
  await capture("Country");
  const button = page.locator("#openDemos");
  const dialog = page.locator("#demos");
  await button.click();
  await dialog.waitFor();
  await capture("Demos");
  const actual = await dialog.locator("a").evaluateAll((nodes) => nodes.map((a) => a.getAttribute("href")));
  assert.deepEqual(
    actual,
    expected.map((d) => d.href)
  );
  await page.keyboard.press("Escape");
  assert.equal(await dialog.isVisible(), false);
  await page.goto(url.href + "#demos");
  await dialog.waitFor();
  await dialog.locator('a[href="#nela/1"]').click();
  await page.locator("#panel").getByText("4 Orchard Lane", { exact: false }).first().waitFor();
  assert.equal(await dialog.isVisible(), false);
  for (const width of [320, 375, 390, 430, 760, 1000, 1150, 1440]) {
    await page.setViewportSize({ width, height: width < 360 ? 568 : 830 });
    await button.click();
    await dialog.waitFor();
    assert.ok(
      await page.evaluate(() => {
        const header = document.querySelector("header"),
          modal = document.querySelector("#demos");
        return header.scrollWidth <= innerWidth && modal.scrollWidth <= modal.clientWidth + 1;
      }),
      "Horizontal overflow at " + width
    );
    if (width === 390) {
      await capture("Demos-Phone");
      const [x, y] = await dialog
        .locator("#featured .scene")
        .first()
        .evaluate((svg) => {
          const m = svg.getScreenCTM();
          return [m.a, m.d];
        });
      assert.ok(Math.abs(x - y) < 0.001, "Phone artwork has the same scale on both axes");
    }
    await page.keyboard.press("Escape");
  }
  await page.fill("#search", "4 Orchard Lane Marindi");
  await page.locator("#results [data-pick]").first().click();
  await page.locator('body[data-detail="true"]').waitFor();
  if (scope !== "portable") {
    assert.equal(requests.filter((id) => id === "addresses.js").length, 1);
    assert.ok(requests.includes("ST-0516.js"), "Marindi street data");
    assert.ok(requests.length < 10, "Only load nearby streets. Loaded " + requests.join(", "));
  }
  for (const href of actual.filter((h) => !h.startsWith("#"))) {
    const target = new URL(href, url);
    target.hash = "";
    accessSync(target);
  }
  assert.deepEqual(errors, []);
  console.log("Verified", actual.length, "demo links, eight layouts and on-demand street search.");
} finally {
  if (errors.length) console.error(errors);
  await browser.close();
}
