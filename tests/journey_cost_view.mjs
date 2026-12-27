import assert from "node:assert/strict";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { readFile } from "node:fs/promises";
const root = resolve(process.argv[2]),
  out = process.argv[3];
const file = resolve(root, "index.html");
assert.match(await readFile(file, "utf8"), /Journey costs/);
if (!out) process.exit(0);
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT);
const browser = await chromium.launch({ headless: true });
try {
  const page = await browser.newPage({ offline: true, viewport: { width: 1500, height: 960 } }),
    errors = [];
  page.setDefaultTimeout(8000);
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (e) => {
    if (e.type() === "error") errors.push(e.text());
  });
  page.on("request", (e) => {
    if (/^https?:/.test(e.url())) errors.push(e.url());
  });
  const wait = async (key) =>
    page.waitForFunction((key) => document.body.dataset.ready === key, key);
  const pick = async (key) => {
    await page.selectOption("#example", key);
    await wait(key);
  };
  const snap = async (name) => {
    await page.waitForTimeout(160);
    await page.screenshot({ path: resolve(out, name + ".png"), fullPage: true });
  };
  await page.goto(pathToFileURL(file).href + "#halvi");
  await wait("halvi");
  assert.match(await page.innerText("#account"), /780/);
  await snap("K1-Pyr");
  await page.click("#home");
  assert.match(await page.innerText("#legs"), /FR-02/);
  await pick("retry");
  assert.match(await page.innerText("#account"), /420/);
  await pick("closed");
  assert.match(await page.innerText("#account"), /2,260/);
  await pick("clinic");
  assert.match(await page.innerText("#account"), /936/);
  await snap("K1-clinic");
  await page.click("#options");
  assert.match(await page.innerText("#report"), /Refund at home\s+936\s+336\s+1,060/);
  assert.match(await page.innerText("#report"), /Fare waiver\s+460\s+0\s+1,060/);
  await page.keyboard.press("Escape");
  const [download] = await Promise.all([page.waitForEvent("download"), page.click("#save")]);
  const data = JSON.parse(await readFile(await download.path(), "utf8"));
  assert.equal(data.cost.total, 1536);
  assert.equal(data.input.route.door, "D-0739-16145");
  await page.selectOption("#support", "voucher");
  await wait("custom");
  // Four meals at 40, one room at 250 and one visit at 50.
  assert.match(await page.innerText("#account"), /460 XSL/);
  await page.click("#compare");
  assert.equal(await page.locator("#list tbody tr").count(), 415);
  await page.selectOption("#zone", "remote-highland");
  assert.equal(await page.locator("#list tbody tr").count(), 47);
  await snap("K1-highlands");
  await page.selectOption("#season", "rain");
  assert.match(await page.innerText("#numbers"), /23 of 47/);
  await page.locator("#list button").first().click();
  await wait("survey");
  await pick("orvan");
  await page.fill("#door", "D-0739-16230");
  await page.locator("#door").blur();
  await wait("error");
  assert.ok(await page.isHidden("#account"));
  await pick("orvan");
  await page.setViewportSize({ width: 390, height: 844 });
  await snap("K1-phone");
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
  await page.click("#edit");
  assert.ok(await page.isVisible("#place"));
  assert.deepEqual(errors, []);
  console.log("Offline K1 desktop and phone passed");
} finally {
  await browser.close();
}
