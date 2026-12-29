import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const [entry, shots] = process.argv.slice(2);
const url = new URL(entry, pathToFileURL(process.cwd() + "/"));
const browser = await chromium.launch({ channel: "chromium" });
try {
  const page = await browser.newPage({
    viewport: { width: 1340, height: 844 },
    reducedMotion: "reduce",
    offline: url.protocol === "file:",
  });
  const failures = [],
    files = [];
  page.on("pageerror", (e) => failures.push(e.message));
  page.on("console", (m) => {
    if (["warning", "error"].includes(m.type())) failures.push(m.text());
  });
  page.on("request", (r) => files.push(new URL(r.url()).pathname.split("/").pop()));
  const ready = () => page.locator("body[data-ready=true]").waitFor({ timeout: 8000 });
  const grab = async (name) => {
    if (shots) await page.locator("#historyYear").blur();
    if (shots) await page.screenshot({ path: resolve(shots, name + ".png") });
  };
  const topic = async (name) => {
    await page.selectOption("#historyTopic", name);
    await ready();
  };
  const slider = page.locator("#historyYear");
  const year = async (key) => {
    await slider.press(key);
    await ready();
  };
  const value = async (expected) => assert.equal(await page.locator("#historyCount").innerText(), expected);
  await page.goto(url.href);
  await ready();
  assert.equal(await page.locator('[data-layer="history"]').count(), 1);
  assert.ok(!files.includes("timeline.js") && !files.some((f) => f.startsWith("detail-")));
  await page.click("[data-layer=history]");
  await ready();
  await value("1,318,200");
  const pixels = () => page.locator("#surface").evaluate((c) => c.toDataURL());
  const recent = await pixels();
  await year("Home");
  await value("1,070,802");
  assert.ok((await pixels()) !== recent);
  assert.match(page.url(), /at=2007/);
  await grab("population");
  await page.locator('#panel [data-pick="XS-0402"]').first().click();
  await page.waitForSelector("body[data-level=commune]");
  await year("End");
  await value("307,800");
  await grab("district");
  await page.click("#all");
  await ready();
  await topic("urban");
  await year("Home");
  await value("13,110");
  await year("ArrowRight");
  await value("84,952");
  assert.match(page.url(), /at=1979/);
  const activeDate = await page.locator(".timeTicks span").nth(1).boundingBox();
  const activeBar = await page.locator("#historyGraph i.now").boundingBox();
  assert.ok(
    Math.abs(activeBar.x + activeBar.width / 2 - activeDate.x - activeDate.width / 2) < 2,
    "The active bar must align with its date"
  );
  await grab("settlements");
  await page.reload();
  await ready();
  await value("84,952");
  await page.locator("#historyGraph i").nth(2).click();
  await ready();
  await value("192,091");
  await year("ArrowLeft");
  await topic("infrastructure");
  assert.equal(await slider.getAttribute("aria-valuetext"), "1979");
  await year("Home");
  await value("1");
  assert.match(await page.innerText("#historyReadout"), /1\s+facility by year-end/);
  await year("End");
  await value("261");
  await grab("health");
  await page.setViewportSize({ width: 390, height: 820 });
  await page.waitForTimeout(220);
  await year("Home");
  await year("ArrowRight");
  await year("ArrowRight");
  assert.match(page.url(), /at=1967/);
  await grab("opening");
  await page.click("#historyPlay");
  await page.waitForFunction(
    () => document.querySelector("#historyYear").getAttribute("aria-valuetext") !== "1967"
  );
  await page.click("#historyPlay");
  await topic("population");
  await year("End");
  await grab("phone");
  assert.ok(await page.locator("#body").evaluate((el) => el.scrollWidth <= el.clientWidth + 1));
  await page.click("#historyClimate");
  await page.waitForSelector("body[data-climate=climate-history]");
  await ready();
  assert.equal(await page.inputValue("#climate-year"), "2024");
  await page.selectOption("#layerSelect", "history");
  await ready();
  assert.equal(await slider.getAttribute("aria-valuetext"), "2024");
  await topic("urban");
  assert.equal(await slider.getAttribute("aria-valuetext"), "2026");
  await topic("climate");
  await page.waitForSelector("body[data-climate=climate-history]");
  assert.equal(await page.inputValue("#climate-year"), "2024");
  assert.deepEqual(failures, []);
  console.log("Timeline passed. Dates, maps, areas, saved links, keyboard, playback, phone and climate.");
} finally {
  await browser.close();
}
