// Run against the Pages output locally, or against the published project URL.
import assert from "node:assert/strict";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const [entry, shots] = process.argv.slice(2);
if (!entry) throw Error("Supply a public map file or URL");
const root = new URL(entry, pathToFileURL(process.cwd() + "/"));
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const browser = await chromium.launch({ channel: "chromium" });
const errors = [];
try {
  const page = await browser.newPage({
    offline: root.protocol === "file:",
    reducedMotion: "reduce",
    viewport: { width: 1440, height: 900 },
  });
  page.setDefaultTimeout(20000);
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error" || m.type() === "warning") errors.push(m.text());
  });
  page.on("requestfailed", (r) => errors.push(r.failure().errorText));
  const tiles = new Set();
  page.on("request", (r) => {
    const u = new URL(r.url());
    if (u.protocol === "data:" || u.protocol === "blob:") return;
    if (u.pathname.includes("/maps/")) tiles.add(u.pathname.split("/").at(-1));
    if (
      u.pathname.endsWith("/tiles/overview.js") &&
      !/^public-v3-[a-f0-9]{16}$/.test(u.searchParams.get("v"))
    )
      errors.push("Missing public overview version");
    if (
      u.origin !== root.origin ||
      (u.pathname !== root.pathname &&
        !["tiles", "street", "climate", "history"].some((k) =>
          u.href.startsWith(new URL("maps/" + k + "/", root).href)
        ))
    )
      errors.push("Unexpected request " + u.pathname);
  });
  const click = (q) => page.locator(q).first().click();
  const capture = async (label) => {
    if (shots) await page.screenshot({ path: resolve(shots, label + ".png") });
  };
  async function ready(title) {
    await page.locator("body[data-ready=true]").waitFor();
    await page.locator("#panel").getByText(title, { exact: false }).first().waitFor();
    assert.equal(
      await page
        .locator('#openDemos,#demos,[data-mode="halvi"],[data-mode="nela"],a[href]:not(#qgisDownload)')
        .count(),
      0
    );
    assert.doesNotMatch(
      (await page.locator("header, main").allTextContents()).join(" "),
      /Halvi|Nela|Delmira|shelter exercise|demos/i
    );
    assert.ok(
      await page.evaluate(() => {
        const rail = document.querySelector("#body");
        return document.documentElement.scrollWidth <= innerWidth && rail.scrollWidth <= rail.clientWidth + 1;
      }),
      "Overflow at " + page.url()
    );
    assert.equal(await page.locator("#mapCaption").textContent(), await page.locator("#scale").textContent());
    assert.doesNotMatch(
      (await page.locator("header, main, #about").allTextContents()).join(" "),
      /fictional|fictitious/i
    );
    assert.deepEqual(errors, []);
  }
  async function visit(hash, title) {
    await page.goto(root.href + hash);
    await ready(title);
  }
  // Capture the proposed link without writing to the user's real clipboard.
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "clipboard", {
      value: {
        writeText: async (url) => {
          window.copiedMap = url;
        },
      },
    });
  });
  await visit("", "Explore Solmara");
  assert.equal(await page.locator("#panel .choice [data-layer]").count(), 10);
  await capture("atlas");
  assert.ok(!tiles.has("history.js"));
  assert.equal(await page.locator("#share").count(), 1);

  await click("#info");
  await page.locator("#about[open]").waitFor();
  const download = page.locator("#about a#qgisDownload[download]");
  if (root.protocol !== "file:" || (await download.count())) {
    assert.ok(await download.isVisible());
    assert.match(await download.getAttribute("href"), /^data\/solmara-qgis\.zip\?v=[0-9a-f]{16}$/);
    assert.match(await download.innerText(), /Download for QGIS/);
  }
  assert.doesNotMatch(
    (await page.locator("#about > :not(details)").allTextContents()).join(" "),
    /demo|Halvi|Nela|workshop|exercise/i
  );
  await page.keyboard.press("Escape");
  for (const hash of ["#halvi/2", "#nela/4", "#demos", "#map", "#downloads"]) {
    await visit(hash, "Explore Solmara");
    await page.waitForURL((u) => u.hash === "#explore/1");
  }
  await page.goto("about:blank");
  await visit("#nela/4", "Explore Solmara");
  await click("#findIcon");
  await page.locator("#results").waitFor();
  assert.doesNotMatch(await page.locator("#results").textContent(), /Halvi|Nela|Delmira|pension/i);
  await page.fill("#search", "Rivara");
  await page.locator('#results [data-pick="LC-040201-02"]').waitFor();
  await page.fill("#search", "Navaro");
  await click('#results [data-pick="ST-0649"]');
  await page.locator("body[data-ready=true][data-towns~='ST-0649']").waitFor();
  assert.equal(await page.locator("body").getAttribute("data-map-layout"), "proposed");
  assert.ok(
    (await page.locator("body").getAttribute("data-towns")).includes("LC-040201-02"),
    "Rivara stays visible beside Navaro"
  );
  assert.ok(
    !tiles.has("LC-040201-02.js"),
    "A neighbourhood preview does not require the full neighbouring town"
  );
  await click("[data-streets]");
  await page.waitForURL((u) => u.hash.includes("view=streets"));
  await capture("navaro-search");
  assert.ok(!tiles.has("addresses.js"), "Finding a city should not fetch every national address");
  await click("#findIcon");
  await page.fill("#search", "4 Orchard Lane Marindi");
  await click("#results [data-pick]");
  await ready("4 Orchard Lane");
  await page.locator("body[data-detail=true]").waitFor();
  await capture("orchard");
  for (const key of ["health", "civil", "cash", "markets", "schools", "older", "access"]) {
    await page.goto(root.href + "#explore/1?layer=" + key);
    await page.waitForFunction((k) => document.querySelector("#layerSelect")?.value === k, key);
    await page.locator("body[data-ready=true]").waitFor();
    if (key === "older" || key === "access") await capture(key);
  }
  await click("#delay");
  await ready("773,729");
  for (const base of ["aerial", "terrain", "map"]) {
    await click('[data-base="' + base + '"]');
    await page.locator('[data-base="' + base + '"][aria-pressed=true]').waitFor();
  }
  for (const [hash, name] of [
    ["#navaro/1", "Port centre"],
    ["#navaro/4", "Market footway"],
    ["#navaro/6", "Old Falcon Avenue"],
    ["#eastmere/1", "The working quay"],
    ["#marindi/1", "Market Square"],
    ["#odrena/1", "Water between the fields"],
    ["#orvan/1", "The western terraces"],
    ["#pyr/2?view=landing", "Carrowen Harbour"],
    ["#pyr/2", "Pyr Village"],
    ["#pyr/5", "Nursing"],
    ["#fenyr/1", "Fenyr"],
    ["#explore/1?layer=health&pick=HF-055", "Approximate location"],
  ]) {
    await visit(hash, name);
    if (hash.includes("marindi") || hash.includes("eastmere")) await capture(hash.slice(1, -2));
  }
  await visit("?view=marindi#map", "Marindi");
  assert.equal(new URL(page.url()).hash, "#explore/1?view=streets&pick=ST-0516");
  for (const [width, height] of [
    [390, 844],
    [340, 640],
    [844, 390],
  ]) {
    await page.setViewportSize({ width, height });
    await visit("#explore/1", "Explore Solmara");
    await capture("home-" + width);
    await click('[data-layer="older"]');
    await ready("91,283");
    await capture("age-" + width);
    assert.ok(await page.locator("#share").isVisible(), "Missing share control at " + width);
    await page.evaluate(() => {
      window.copiedMap = null;
    });
    await click("#share");
    assert.equal(await page.evaluate(() => window.copiedMap), page.url());
  }
  assert.deepEqual(errors, []);
  console.log("Public Maps passed. Three base maps, ten layers, seven guides, search, mobile and old links.");
} finally {
  await browser.close();
}
