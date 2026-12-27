// Exercise the same entry point from a checkout or a server mounted below a path.
import assert from "node:assert/strict";
import { accessSync } from "node:fs";

const root = new URL(process.argv[2] || "../index.html", import.meta.url);
const stories = new URL("stories.html", root);
if (!process.argv[2]) accessSync(stories);
assert.ok(["file:", "http:", "https:"].includes(root.protocol));
const offline = root.protocol === "file:";
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const browser = await chromium.launch({ channel: "chromium" });
const errors = [];
try {
  const page = await browser.newPage({ offline, reducedMotion: "reduce", serviceWorkers: "block" });
  page.setDefaultTimeout(10000);
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (["error", "warning"].includes(m.type())) errors.push(m.text());
  });
  page.on("requestfailed", (r) => errors.push(r.failure().errorText));
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (["data:", "blob:"].includes(url.protocol)) return route.continue();
    if (offline ? url.protocol === "file:" : url.origin === root.origin) return route.continue();
    errors.push("Unexpected request outside the demo origin");
    return route.abort();
  });

  async function maps(suffix, mode, text) {
    // Start fresh so a previous map's hash handler cannot mask a broken direct link.
    await page.goto("about:blank");
    await page.goto(root.href + suffix);
    await page
      .locator('body[data-ready="true"] nav [data-mode="' + mode + '"][aria-pressed="true"]')
      .waitFor();
    await page.locator("#panel").getByText(text).first().waitFor();
    const actual = new URL(page.url());
    const expected = new URL(root.href + suffix);
    assert.equal(actual.search, expected.search);
    if (expected.hash.includes("/")) assert.equal(actual.hash, expected.hash);
  }

  async function legacy(suffix) {
    await page.goto(root.href + suffix, { waitUntil: "commit" });
    await page.waitForURL(stories.href + suffix);
    await page.locator("#map.leaflet-container").waitFor();
    await page.locator("#ce-person").waitFor();
    assert.equal(page.url(), stories.href + suffix);
  }

  await maps("", "explore", "415 settlements");
  await maps("?utm_source=demo%20day", "explore", "415 settlements");
  await maps("#nela/4", "nela", "receipt");
  await maps("#halvi/1?weather=rain", "halvi", "11:58");
  await maps("#explore/1?layer=access", "explore", "845,416");

  // A stale archive must give the presenter a useful error. Replacing the
  // stale file and retrying on the same page must start a fresh read.
  await maps("", "explore", "415 settlements");
  await page.route(
    /\/maps\/tiles\/addresses\.js(?:\?|$)/,
    (r) =>
      r.fulfill({ contentType: "application/javascript", body: 'solmaraTile("addresses",null,"earlier");' }),
    { times: 1 }
  );
  await page.fill("#search", "4 Orchard Lane Marindi");
  await page
    .locator("#results")
    .getByText(/Mixed map editions/)
    .waitFor();
  assert.equal(await page.locator("#results [data-pick]").count(), 0);
  await page.fill("#search", "4 Orchard Lane, Marindi");
  await page.locator("#results [data-pick]").first().click();
  await page.waitForSelector('body[data-detail="true"]');
  assert.match(await page.locator("#panel").textContent(), /4 Orchard Lane/);

  // A late street file cannot send a presenter back to a discarded address.
  await maps("", "explore", "415 settlements");
  const tile = /\/maps\/tiles\/ST-0516\.js(?:\?|$)/;
  let received, release;
  const intercepted = new Promise((resolve) => {
    received = resolve;
  });
  const gate = new Promise((resolve) => {
    release = resolve;
  });
  await page.route(
    tile,
    async (route) => {
      received();
      await gate;
      await route.continue();
    },
    { times: 1 }
  );
  await page.evaluate(() => {
    location.hash = "#explore/1?pick=ST-0516.0";
  });
  await Promise.race([intercepted, page.waitForRequest(tile)]);
  await page.evaluate(() => {
    location.hash = "#nela/4";
  });
  await page.locator('nav [data-mode="nela"][aria-pressed="true"]').waitFor();
  release();
  await page.waitForSelector('body[data-detail="true"]');
  assert.equal(new URL(page.url()).hash, "#nela/4");
  await page.locator("#panel").getByText("receipt", { exact: false }).first().waitFor();

  await maps("#explore/1?pick=I1-MK-ST-0012", "explore", "Eastmere Central Market");
  assert.match(await page.locator("#panel").textContent(), /Proposed market/);
  assert.match(await page.locator("#panel").textContent(), /Settlement proxy/);
  await page.fill("#search", "Eastmere Central Market");
  assert.match(await page.locator('#results [data-pick="I1-MK-ST-0012"]').textContent(), /Proposed market/);
  await maps("#explore/1?pick=MK-001", "explore", "Marindi Market Hall");
  assert.doesNotMatch(await page.locator("#panel").textContent(), /Proposed market/);
  assert.match(await page.locator("#panel").textContent(), /Mapped entrance/);

  await legacy("?view=marindi#map");
  await page.locator('[data-view="marindi"][aria-pressed="true"]').waitFor();
  await legacy("?lang=ar&scenario=SCN-01#map");
  await page.locator('html[lang="ar"][dir="rtl"]').waitFor();
  assert.equal(await page.inputValue("#ce-scenario"), "SCN-01");
  assert.equal(await page.inputValue("#ce-person"), "P-001");
  await legacy("#downloads");
  await page.locator('#downloads:target a[href="data/solmara-web-map.zip"]').waitFor();
  await legacy("#map");
  await page.locator("#map:target").waitFor();

  // A saved language or trip can have no fragment at all.
  for (const param of [
    "lang=fr",
    "view=navaro",
    "camera=-10.332713,79.191008,10",
    "shading=population",
    "toggle=ce-homes",
    "person=P-001",
    "place=ST-0516",
    "site=MK-001",
    "scenario=SCN-01",
    "destination=MK-001",
    "mode=foot",
    "season=rainy",
    "district=XS-0202",
    "theme=poverty",
  ]) {
    await legacy("?utm_source=demo%20day&" + param);
  }

  await maps("?utm_source=demo%20day#halvi", "halvi", "17:57");
  await page.evaluate(() => {
    location.hash = "#map";
  });
  await page.waitForURL(stories.href + "?utm_source=demo%20day#map");
  await page.locator("#map.leaflet-container:target").waitFor();
  assert.deepEqual(errors, []);
  console.log("Passed Maps entry, direct links and historical service story URLs.");
} finally {
  if (errors.length) console.error(errors);
  await browser.close();
}
