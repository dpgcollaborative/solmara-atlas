// Follow every visible Demos destination, including dynamically loaded studies.
// Use the actual extracted folder to catch missing assets that exist in a checkout.
import assert from "node:assert/strict";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { demoLinks } from "../maps/explore/entry.mjs";

const [file = "index.html", scope = "site"] = process.argv.slice(2);
const url = pathToFileURL(resolve(file));
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const browser = await chromium.launch({ channel: "chromium", args: ["--enable-unsafe-swiftshader"] });
const errors = [];
const ready = {
  "stories.html#map": "#map.leaflet-container",
  "stories.html#downloads": "#downloads:target",
  "miniature/index.html": "canvas[data-ready]",
  "maps/coverage.html": "#area option",
  "data/reconciled/index.html#mode=civil&area=XS-040204": "#area option",
  "data/partner-demos/index.html": "#roles",
  "journeys/index.html#orra": "#decision",
  "emergency/index.html": "#exercises [aria-current=page]",
  "data/agriculture/index.html": "#case[data-key]",
  "data/baseline-options/index.html#demo": "#exercise",
  "data/infrastructure-history/index.html": "#facts",
  "data/infrastructure/Infrastructure.html": "#place option",
  "data/reference/index.html": "#dots>*",
  "data/reconciled/journeys/index.html": "body[data-ready]",
  "data/mobility-national/index.html": "#place option",
  "data/regional-access/index.html": "body[data-ready]",
  "data/journey-costs/index.html#halvi": "#family option",
};
try {
  const page = await browser.newPage({
    offline: true,
    reducedMotion: "reduce",
    viewport: { width: 1370, height: 920 },
  });
  page.setDefaultTimeout(15000);
  let current;
  page.on("pageerror", (err) => errors.push([current, err.message]));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push([current, m.text()]);
  });
  page.on("requestfailed", (r) => errors.push([current, r.url().split("/").at(-1), r.failure().errorText]));
  page.on("request", (r) => {
    if (!/^(file|data|blob):/.test(r.url())) errors.push([current, "external request"]);
  });
  const links = demoLinks(scope);
  for (const { href, group } of links.filter((d) => !d.href.startsWith("#"))) {
    current = href;
    await page.goto(url.href + "#demos");
    await page.locator("#demos").waitFor();
    const section = page.getByRole("region", { name: group, exact: true, includeHidden: true });
    const id = await section.getAttribute("id");
    await page.locator('#filters [aria-controls="' + id + '"]').click();
    await Promise.all([
      page.waitForURL((u) => u.pathname === new URL(href, url).pathname),
      section.locator('a[href="' + href + '"]').click(),
    ]);
    if (href === "world/index.html") {
      await page.waitForFunction(() => window.marindiWorld?.ready, undefined, { timeout: 35000 });
    } else {
      assert.ok(ready[href], "Add a ready check for " + href);
      await page.waitForSelector(ready[href], { state: "attached" });
      if (ready[href] === "#area option") assert.equal(await page.locator(ready[href]).count(), 498);
      if (ready[href] === "#place option") assert.equal(await page.locator(ready[href]).count(), 415);
    }
    if (href.startsWith("data/reconciled/index.html")) {
      assert.equal(await page.inputValue("#area"), "XS-040204");
      await page.waitForSelector('[data-mode="civil"][aria-pressed="true"]');
    }
    if (href === "journeys/index.html#orra")
      assert.equal(await page.locator("#decision").getAttribute("data-path"), "orra");
    assert.equal(new URL(page.url()).pathname, new URL(href, url).pathname, href);
    assert.deepEqual(errors, []);
    console.log("Opened", href);
  }
  if (scope !== "portable") {
    for (const [story, step] of [
      ["nela", 7],
      ["halvi", 5],
    ]) {
      current = story;
      await page.goto(url.href + "#" + story + "/" + step);
      await page.locator(".workshop").click();
      await page.waitForSelector("#decision");
      assert.equal(new URL(page.url()).hash, "#" + story);
      assert.equal(await page.locator("#decision").getAttribute("data-path"), story);
      await page.goBack();
      await page.waitForSelector(".workshop");
      assert.equal(new URL(page.url()).hash, "#" + story + "/" + step);
    }
    await page.goto(url.href + "?lang=ar#map", { waitUntil: "commit" });
    await page.waitForSelector('html[lang="ar"] #ce-person');
    await page.waitForLoadState("load");
    await page.locator("a[data-maps-home]").click();
    await page.locator('body[data-ready="true"] nav [data-mode="explore"][aria-pressed="true"]').waitFor();
    assert.equal(new URL(page.url()).pathname, url.pathname);
  } else {
    await page.goto(url.href + "#nela/7");
    await page.locator("#panel h1").waitFor();
    assert.equal(await page.locator(".workshop").count(), 0);
  }
  assert.deepEqual(errors, []);
  console.log("Verified all " + scope + " companions and story handoffs.");
} finally {
  if (errors.length) console.error(errors);
  await browser.close();
}
