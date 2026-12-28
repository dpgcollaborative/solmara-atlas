import assert from "node:assert/strict";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { readFile } from "node:fs/promises";
const folder = resolve(process.argv[2]),
  output = process.argv[3];
const check = JSON.parse(
  (await readFile(resolve(folder, "access.js"), "utf8")).trim().slice("const access=".length, -1),
);
assert.equal(check.length, 415);
assert.equal(new Set(check.map((r) => r.key)).size, 415);
assert.equal(
  check.reduce((a, p) => a + p.residents, 0),
  1318200,
);
assert.equal(check.find((p) => p.key === "ST-0739").storm, null);
assert.ok(check.find((p) => p.key === "ST-0904").dry.metres > 16000);
if (!output) process.exit(0);
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT);
const browser = await chromium.launch({ headless: true });
try {
  const page = await browser.newPage({ offline: true, viewport: { width: 1500, height: 960 } });
  const errors = [];
  page.setDefaultTimeout(10000);
  page.on("console", (e) => {
    if (e.type() === "error") errors.push(e.text());
  });
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("request", (r) => {
    if (/^http/.test(r.url())) errors.push(r.url());
  });
  const url = pathToFileURL(resolve(folder, "index.html")).href;
  const ready = async (id) => page.waitForFunction((id) => document.body.dataset.ready === id, id);
  const snap = async (name) => {
    await page.waitForTimeout(180);
    await page.screenshot({ path: resolve(output, name + ".png"), fullPage: true });
  };
  await page.goto(url);
  await ready("HF-013");
  assert.match(await page.innerText("#summary"), /13:45/);
  assert.match(await page.innerText("#summary"), /past closing/);
  assert.match(await page.innerText("#out"), /15:32/);
  assert.match(await page.innerText("#back"), /No service/);
  await snap("pyr");
  await page.click('[data-mode="ferry"]');
  await snap("boarding");
  assert.match(await page.innerText("#detail"), /10:15/);
  await page.click("#back");
  assert.match(await page.innerText("#steps"), /midnight/);
  await page.selectOption("#delay", "60");
  await ready("HF-013");
  assert.match(await page.innerText("#out"), /16:32/);
  assert.match(await page.innerText("#summary"), /Outside assumed hours/);
  await page.selectOption("#example", "chair");
  await ready("HF-009");
  await page.selectOption("#landing", "mainland");
  await ready("HF-009");
  assert.match(await page.innerText("#summary"), /Steps at the mainland landing/);
  await page.selectOption("#landing", "level");
  await ready("HF-009");
  await page.selectOption("#crew", "unavailable");
  await ready("HF-009");
  assert.match(await page.innerText("#summary"), /No boarding team/);
  await page.selectOption("#example", "bank");
  await ready("BK-006");
  await page.click("#back");
  assert.match(await page.innerText("#steps"), /14:15/);
  await page.selectOption("#weather", "storm");
  await ready("BK-006");
  assert.match(await page.innerText("#out"), /No link/);
  await page.selectOption("#example", "nor");
  await ready("MK-001");
  await page.click('[data-mode="bus"]');
  const old = await page.innerText("#out");
  await page.click("#sold");
  await ready("MK-001");
  assert.notEqual(await page.innerText("#out"), old);
  await page.click("#network");
  await snap("coverage");
  await page.keyboard.press("Escape");
  await page.selectOption("#example", "south");
  await ready("HF-006");
  await page.selectOption("#weather", "rain");
  await ready("HF-006");
  assert.match(await page.innerText("#detail"), /B09/);
  await page.selectOption("#example", "islands");
  await ready("ST-0739");
  assert.match(await page.innerText("#out"), /No service/);
  await page.selectOption("#example", "galel");
  await ready("MK-001");
  await page.selectOption("#place", "ST-0516");
  await ready("MK-001");
  await page.fill("#search", "D-0516-10584");
  await page.press("#search", "Enter");
  await ready("MK-001");
  assert.match(await page.innerText("#origin"), /10584/);
  const event = page.waitForEvent("download");
  await page.click("#save");
  const download = await event;
  const trip = JSON.parse(await readFile(await download.path(), "utf8"));
  assert.equal(trip.destination_door, "D-0516-10948");
  assert.equal(trip.options.door, "D-0516-10584");
  await download.delete();
  await page.selectOption("#example", "orvan");
  await ready("HF-013");
  await snap("orvan");
  await page.reload();
  await ready("HF-013");
  assert.equal(await page.inputValue("#place"), "ST-0904");
  await page.setViewportSize({ width: 390, height: 844 });
  await snap("phone");
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.click("#edit");
  await page.selectOption("#example", "bank");
  await ready("BK-006");
  await page.goto(url + "?bad#place=ST-0739&door=unknown&site=BK-006");
  await page.waitForSelector("#error:visible");
  assert.deepEqual(errors, []);
  console.log(
    "Offline desktop, phone, timetable, full bus, storm, recovery and bookmark cases passed",
  );
} finally {
  await browser.close();
}
