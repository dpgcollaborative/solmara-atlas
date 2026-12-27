// Always check data and calculations. Supply SOLMARA_PLAYWRIGHT for the offline viewer checks.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { runInNewContext, Script } from "node:vm";

const folder = resolve(process.argv[2] || "data/reconciled/journeys");
const read = (file) => readFile(resolve(folder, file), "utf8");
const view = await read("view.js");
new Script(view);
const { session, study } = runInNewContext(
  (await read("journeys.js")) + "\n" + view.split("// Interface")[0] + "\n;({session, study})",
);
assert.equal(study.edition, "2026.8-J2");
assert.equal(study.sites.length, 1297);
assert.equal(study.sites.filter((s) => s.source === "authored").length, 14);
const centres = study.sites.filter((s) => s.source === "register");
assert.equal(centres.length, 95);
assert.equal(study.sites.some((s) => s.source === "I1" && s.category === "health"), false);
for (const site of centres) {
  assert.equal(site.stop_id, site.place_id);
  assert.equal(session(site, 2, 540, null), null);
  assert.equal(site.days || site.opens || site.closes || site.door_id, "");
}
console.log("J2 inventory and unknown hours passed");
if (!process.env.SOLMARA_PLAYWRIGHT) process.exit(0);
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT);
const browser = await chromium.launch({ headless: true });
try {
  const page = await browser.newPage({ offline: true, viewport: { width: 1366, height: 900 } });
  const errors = [];
  page.on("pageerror", (error) => errors.push(String(error)));
  page.on("console", (msg) => { if (msg.type() === "error") errors.push(msg.text()); });
  page.on("request", (r) => { if (/^http/.test(r.url())) errors.push(r.url()); });
  page.setDefaultTimeout(10000);
  const url = pathToFileURL(resolve(folder, "index.html")).href;
  const ready = (site) => page.waitForFunction((id) => document.body.dataset.ready === id, site);
  const choose = async (value, site) => {
    await page.selectOption("#example", value);
    await ready(site);
  };
  await page.goto(url);
  await ready("MK-001");
  assert.equal(await page.getAttribute("#proposal", "data-status"), "assistance");
  await choose("register", "HF-080");
  assert.match(await page.textContent("#title"), /Copper Gate/);
  assert.match(await page.textContent("#info"), /stop only/i);
  assert.match(await page.textContent("#arrival"), /missing/i);
  assert.match(await page.textContent("#proposal"), /No time/);
  assert.equal(await page.locator("#site option").count(), 95);
  await page.click("#details");
  assert.match(await page.textContent("#report"), /hours unknown/i);
  await page.keyboard.press("Escape");
  await page.click("#coverage");
  assert.match(await page.textContent("#report"), /102 health centres/);
  assert.match(await page.textContent("#report"), /1,038,804/);
  await page.keyboard.press("Escape");
  await page.selectOption("#site", "HF-079");
  await ready("HF-079");
  assert.match(await page.textContent("#title"), /Strenga/);
  await page.click("#reverse");
  await ready("HF-079");
  await page.reload();
  await ready("HF-079");
  assert.equal(await page.getAttribute("#reverse", "aria-pressed"), "true");
  await choose("island", "HC-001");
  assert.equal(await page.locator("#site option").count(), 7);
  assert.match(await page.textContent("#arrival"), /17:47/);
  await choose("payment", "AT-002");
  assert.match(await page.textContent("#info"), /10948X/);
  await choose("hall", "SC-006");
  assert.match(await page.textContent("#info"), /07654X/);
  await choose("camp", "SITE-ST-0904");
  assert.match(await page.textContent("#info"), /Temporary site/);
  await page.setViewportSize({ width: 390, height: 844 });
  await choose("register", "HF-080");
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
  if (process.argv[3]) await page.screenshot({ path: resolve(process.argv[3]), fullPage: true });
  await page.goto(url + "?stale#ST-0516/D-0516-10584/I1-P-0202-HC-12/walk/dry/mixed/1/0/2/09:00");
  await page.waitForSelector("#reset");
  assert.match(await page.textContent("#busy"), /unavailable/);
  assert.deepEqual(errors, []);
  console.log("J2 desktop and phone interactions passed offline");
} finally {
  await browser.close();
}
