// Run against the actual portable output, without a server or external requests.
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";
import { accessSync } from "node:fs";
import { resolve } from "node:path";

const [file, shots] = process.argv.slice(2);
accessSync(file);
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const browser = await chromium.launch({ channel: "chromium" });
const url = pathToFileURL(resolve(file)).href;
const errors = [];
try {
  const page = await browser.newPage({
    viewport: { width: 1440, height: 910 },
    offline: true,
    reducedMotion: "reduce",
  });
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (["error", "warning"].includes(m.type())) errors.push(m.text());
  });
  page.on("request", (r) => {
    if (!/^(file|data|blob):/.test(r.url())) errors.push("external request");
  });
  const click = (selector) => page.locator(selector).first().click({ timeout: 4000 });
  const expectText = async (s) => {
    await page
      .locator("#panel")
      .getByText(s, { exact: false })
      .first()
      .waitFor({ state: "visible", timeout: 3500 });
  };
  const capture = async (name) => {
    await page.evaluate(() => document.fonts.ready);
    await page.waitForFunction(() => document.body.dataset.ready === "true");
    if (shots) await page.screenshot({ path: resolve(shots, name + ".png") });
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  };
  await page.goto(url);
  await page.waitForSelector("body[data-ready=true]", { timeout: 8000 });
  await expectText("Explore Solmara");
  await click('nav [data-mode="halvi"]');
  await expectText("17:57");
  await capture("Solmara-Maps");
  await click('[data-weather="rain"]');
  await expectText("11:58");
  await capture("Halvi-Rain");
  await click("#next");
  await page.waitForFunction(() => document.body.dataset.detail === "true");
  await capture("Pyr");
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("ArrowRight");
  await expectText("13:46");
  await capture("Bank");
  await click("#next");
  await click("[data-retry='1']");
  await expectText("540");
  await page
    .locator('#markers button[aria-label*="Wed 05:00"]')
    .waitFor({ state: "attached", timeout: 2000 });
  await click('[data-mode="nela"]');
  await expectText("4 Orchard Lane");
  await capture("Nela");
  await click('[data-step="3"]');
  await expectText("receipt");
  await click('[data-step="5"]');
  await page.selectOption("#check", "refused");
  await expectText("draft");
  await capture("Nela-Check");
  const saved = page.url();
  await page.reload();
  await page.waitForSelector("#check");
  assert.equal(await page.inputValue("#check"), "refused");
  assert.equal(saved, page.url());
  await click('[data-mode="explore"]');
  await capture("Explore");
  await click('[data-base="aerial"]');
  await capture("Aerial");
  await click('[data-base="map"]');
  await click('[data-layer="access"]');
  await expectText("845,416");
  await click("#delay");
  await expectText("773,729");
  await click('[data-base="terrain"]');
  await capture("Terrain");
  await page.fill("#search", "4 Orchard Lane Marindi");
  await click("#results [data-pick]");
  await expectText("4 Orchard Lane");
  await click('[data-base="aerial"]');
  await capture("Orchard");
  await page.fill("#search", "I1-AT-0101-001");
  await click("#results [data-pick]");
  await expectText("Candidate");
  await page.fill("#search", "Marindi");
  await page.keyboard.press("Enter");
  await expectText("62,800");
  await click("#all");
  await page.selectOption("#layerSelect", "civil");
  await page.fill("#search", "Pyr Village");
  await page.keyboard.press("Enter");
  await expectText("Pyr National ID Outreach");
  await page.fill("#search", "HF-014");
  await click("#results [data-pick]");
  await expectText("Approximate location");
  await expectText("No mapped entrance.");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(url + "#halvi/1?weather=rain");
  await expectText("11:58");
  await capture("Phone");
  async function pinAboveSheet(name) {
    const b = await page
      .locator('#markers button[aria-label*="' + name + '"]')
      .first()
      .boundingBox({ timeout: 2000 });
    const sheet = await page.locator("#panel").boundingBox();
    assert.ok(
      b && b.y + b.height < sheet.y && b.x >= 0 && b.x + b.width <= 390,
      "Pin obscured " + name + JSON.stringify(b)
    );
  }
  await pinAboveSheet("Pyr Village");
  await click("#next");
  await click("#next");
  await capture("Jetty");
  await pinAboveSheet("Pyr jetty");
  await click('[data-mode="nela"]');
  await click("#next");
  await capture("Phone-Nela");
  await click("#info");
  await page.keyboard.press("Escape");
  assert.equal(await page.locator("dialog[open]").count(), 0);
  await page.setViewportSize({ width: 320, height: 568 });
  await click('nav [data-mode="halvi"]');
  await capture("Small");
  await pinAboveSheet("Pyr Village");
  await page.setViewportSize({ width: 1280, height: 768 });
  await page.emulateMedia({ reducedMotion: "no-preference" });
  await click('nav [data-mode="explore"]');
  await page.waitForFunction(() => document.querySelector("#scale").textContent.includes("km"));
  await page.fill("#search", "4 Orchard Lane Marindi");
  await click("#results [data-pick]");
  await page.waitForFunction(
    () => {
      const marker = document
        .querySelector("#markers button[aria-label*='Orchard Lane']")
        ?.getBoundingClientRect();
      const scale = document.querySelector("#scale").textContent;
      return (
        marker &&
        Math.abs(marker.x + 19 - 794) < 2 &&
        ["50 m", "20 m"].includes(scale) &&
        document.body.dataset.detail === "true"
      );
    },
    undefined,
    { timeout: 5000 }
  );
  await capture("Street");
  await page.mouse.move(900, 400);
  const former = await page.locator("#scale").textContent();
  await page.mouse.wheel(0, -150);
  await page.waitForFunction((value) => document.querySelector("#scale").textContent !== value, former);
  await page.mouse.move(900, 420);
  await page.mouse.down();
  await page.mouse.move(810, 345, { steps: 5 });
  await page.mouse.up();
  await click("#frame");
  await page.waitForFunction((value) => document.querySelector("#scale").textContent === value, former);
  assert.deepEqual(errors, []);
  console.log("Passed offline desktop, phone, routing, layers, address search and both stories.");
} finally {
  if (errors.length) console.error(errors);
  await browser.close();
}
