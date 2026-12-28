import assert from "node:assert/strict";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { readFile } from "node:fs/promises";
import { runInNewContext } from "node:vm";
const folder = resolve(process.argv[2]),
  output = process.argv[3];
const view = await readFile(new URL("../scripts/service_journey_view.js", import.meta.url), "utf8");
const read = (f) => readFile(resolve(folder, f), "utf8");
const { regional, session, study } = runInNewContext(
  (await read("journeys.js")) +
    "\n" +
    view.split("// Interface")[0] +
    "\n;({regional,session,study})",
);
assert.equal(study.sites.length, 1297);
assert.equal(study.places.length, 415);
assert.equal(regional("ST-0739", "ST-0516", "walk", "dry"), null);
assert.equal(regional("ST-0739", "ST-0516", "mixed", "storm"), null);
assert.ok(regional("ST-0739", "ST-0516", "mixed", "rain").ferries.length);
assert.equal(
  session({ days: "2", opens: "08:00", closes: "12:00" }, 1, 1439, 8 * 3600 + 60).available,
  true,
);
assert.equal(
  session({ days: "2", opens: "08:00", closes: "12:00" }, 2, 660, 3600).available,
  false,
);
assert.equal(
  session(
    { days: "2", opens: "08:00", closes: "12:00", special_hours: "early_ferry_days" },
    2,
    400,
    300,
  ).early,
  true,
);
if (!output) process.exit(0);
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT);
const browser = await chromium.launch({ headless: true });
try {
  const page = await browser.newPage({ offline: true, viewport: { width: 1440, height: 960 } });
  const errors = [];
  page.setDefaultTimeout(10000);
  page.on("pageerror", (e) => errors.push(String(e)));
  page.on("console", (e) => {
    if (e.type() === "error") errors.push(e.text());
  });
  page.on("request", (r) => {
    if (/^http/.test(r.url())) errors.push(r.url());
  });
  const url = pathToFileURL(resolve(folder, "index.html")).href;
  const shot = async (name) => {
    await page.waitForTimeout(180);
    await page.screenshot({ path: resolve(output, name + ".png"), fullPage: true });
  };
  const ready = async (id) => {
    await page.waitForFunction((id) => document.body.dataset.ready === id, id);
  };
  await page.goto(url);
  await ready("MK-001");
  await shot("market");
  await page.fill("#door", "D-0516-10749");
  await page.keyboard.press("Enter");
  await ready("MK-001");
  assert.match(await page.innerText("#home"), /10749/);
  await page.fill("#door", "4 Orchard Lane");
  await page.keyboard.press("Enter");
  await ready("MK-001");
  assert.match(await page.innerText("#home"), /10584/);
  assert.equal(await page.isVisible("#modeField"), false);
  assert.equal(await page.textContent("#condition").then((s) => s.includes("Needs help")), true);
  assert.equal(await page.getAttribute("#baseline", "data-status"), "blocked");
  assert.equal(await page.getAttribute("#proposal", "data-status"), "assistance");
  await page.click("#baseline");
  await page.click("#proposal");
  await page.click("#details");
  await page.waitForSelector("dialog[open]");
  await page.keyboard.press("Escape");
  await page.selectOption("#source", "extra");
  await page.selectOption("#site", "I1-MK-ST-0012");
  await ready("I1-MK-ST-0012");
  assert.match(await page.textContent("#arrival"), /missing/);
  await page.selectOption("#source", "authored");
  await ready("MK-001");
  await page.selectOption("#category", "payment");
  await ready("AT-002");
  assert.match(await page.innerText("#info"), /10948X/);
  await page.selectOption("#source", "extra");
  await page.selectOption("#host", "ST-0516");
  await page.selectOption("#site", "I1-AT-0202-001");
  await ready("I1-AT-0202-001");
  assert.match(await page.textContent("#info"), /11029/);
  await page.selectOption("#source", "authored");
  await ready("AT-002");
  await page.selectOption("#category", "health");
  await ready("HC-001");
  await page.click("#coverage");
  await page.waitForSelector("dialog[open]");
  await shot("coverage");
  await page.keyboard.press("Escape");
  await page.selectOption("#example", "island");
  await ready("HC-001");
  await shot("island");
  await page.selectOption("#weather", "storm");
  await ready("HC-001");
  assert.equal(await page.getAttribute("#proposal", "data-status"), "disconnected");
  await page.selectOption("#example", "hall");
  await ready("SC-006");
  assert.match(await page.innerText("#info"), /07654X/);
  await page.click("#reverse");
  await ready("SC-006");
  await page.reload();
  await ready("SC-006");
  assert.equal(await page.getAttribute("#reverse", "aria-pressed"), "true");
  await page.selectOption("#example", "camp");
  await ready("SITE-ST-0904");
  await shot("camp");
  await page.locator("#legs button").last().click();
  await shot("path");
  await page.setViewportSize({ width: 390, height: 844 });
  await shot("phone");
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
  await page.goto(url.split("#")[0] + "?test#ST-0516/D-missing/MK-001/chair/dry/mixed/1/0/2/09:00");
  await page.waitForFunction(() =>
    document.querySelector("#busy").textContent.includes("unavailable"),
  );
  assert.ok(page.url().includes("D-missing"));
  await page.click("#reset");
  await ready("MK-001");
  await page.goto(url + "?bank#ST-0271/D-0271-08137/BK-006/walk/dry/mixed/0/0/2/08:30");
  await ready("BK-006");
  assert.match(await page.innerText("#arrival"), /ferry/i);
  assert.deepEqual(errors, []);
  console.log("Offline service journeys passed");
} finally {
  await browser.close();
}
