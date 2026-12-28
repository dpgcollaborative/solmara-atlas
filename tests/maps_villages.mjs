// Exercise a landing, a mountain trail and registered doors with no network.
import assert from "node:assert/strict";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
const [file = "index.html", shots] = process.argv.slice(2);
const url = pathToFileURL(resolve(file)).href;
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const browser = await chromium.launch({ channel: "chromium" });
const errors = [];
try {
  const page = await browser.newPage({
    offline: true,
    viewport: { width: 1440, height: 910 },
    reducedMotion: "reduce",
  });
  page.setDefaultTimeout(7500);
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (msg) => {
    if (["error", "warning"].includes(msg.type())) errors.push(msg.text());
  });
  page.on("request", (r) => {
    if (!/^(file|blob|data):/.test(r.url())) errors.push("Network request");
  });
  const settle = async () => {
    await page.evaluate(
      () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve(true))))
    );
    await page.locator('body[data-ready="true"]').waitFor();
  };
  const shot = async (n) => {
    if (shots) await page.screenshot({ path: resolve(shots, n + ".png") });
  };
  const go = async (hash) => {
    await page.goto(url + hash);
    await settle();
  };
  const tap = async (who) => {
    await page.locator(who).first().click();
    await settle();
  };
  const panel = () =>
    page
      .locator("#panel")
      .allInnerTexts()
      .then(([value]) => value);
  const has = async (text) =>
    assert.ok((await panel()).includes(text), "Missing " + text + " on " + page.url());
  const check = async (mode, step) => {
    assert.equal(new URL(page.url()).hash.split("?")[0], "#" + mode + "/" + step);
    await page.locator('#panel [data-guide="' + mode + '"]').waitFor();
    assert.ok(
      await page.evaluate(() => {
        const body = document.querySelector("#body"),
          bar = document.querySelector("#foot");
        return (
          document.documentElement.scrollWidth <= innerWidth &&
          body.scrollWidth <= body.clientWidth + 1 &&
          bar.scrollWidth <= bar.clientWidth + 1 &&
          bar.getBoundingClientRect().bottom <= innerHeight + 1 &&
          document.querySelectorAll("#foot [data-step]").length === 5
        );
      }),
      "Guide overflow on " + page.url()
    );
    assert.equal(await page.locator('nav [data-mode="explore"]').getAttribute("aria-pressed"), "true");
    await has(titles[mode][step - 1]);
  };
  const titles = {
    pyr: ["Pyr Island", "The walk to the jetty", "Pyr Village", "Two visiting teams", "Pyr Nursing Station"],
    fenyr: ["Fenyr", "Between the gardens", "The school trail", "Fenyr Primary", "The first bus"],
  };
  const slider = page.locator("#villageScrub");
  async function scrub(last) {
    await slider.press("End");
    await settle();
    assert.equal(await slider.inputValue(), "1000");
    assert.ok((await slider.getAttribute("aria-valuetext")).includes(last));
    await slider.press("Home");
    await settle();
    assert.equal(await slider.inputValue(), "0");
    await tap("#villagePlay");
    await page.waitForFunction(() => +document.querySelector("#villageScrub").value > 0);
    await tap("#villagePlay");
    assert.equal(await page.locator("#villagePlay").getAttribute("aria-pressed"), "false");
    await slider.press("End");
    await settle();
  }
  await go("#pyr/2?view=landing");
  assert.match(await page.title(), /^Pyr Landing/);
  for (const mode of ["pyr", "fenyr"]) {
    await go("#" + mode + "/2");
    await page.fill("#search", "Hospital access in rain");
    await tap('#results [data-layer="access"]');
    assert.equal(new URL(page.url()).hash, "#explore/1?layer=access");
    await has("845,416");
  }
  await go("");
  for (const mode of ["pyr", "fenyr"]) {
    await tap('#panel [data-mode="' + mode + '"]');
    for (let step = 1; step <= 5; step++) {
      await check(mode, step);
      await shot(mode + step);
      if (mode === "pyr") {
        if (step === 1) {
          await has("10,218");
          await has("3,780");
          assert.equal(await page.locator("#panel [data-islander]").count(), 8);
        } else if (step === 2) {
          await has("5.4 km");
          await has("1 h 49 min");
          await tap('[data-weather="rain"]');
          await has("2 h 43 min");
          await scrub("5.4 km");
          await tap("#landing");
          await shot("Pyr-landing");
          await tap("#frame");
        } else if (step === 3) {
          assert.equal(await page.locator("#panel [data-door]").count(), 4);
          await tap('[data-buildings="flat"]');
          await tap('[data-base="aerial"]');
          await page.reload();
          await settle();
          await check("pyr", 3);
          assert.equal(await page.locator('[data-buildings="flat"]').getAttribute("aria-pressed"), "true");
          await shot("Pyr-plan");
          await tap('[data-buildings="raised"]');
          await tap('[data-base="map"]');
        } else if (step === 4) {
          await has("224");
          await has("45");
          await tap('#panel [data-door="D-0739-16399"]');
          await has("1 Landing Road");
          await has("D-0739-16399");
          assert.match(page.url(), /pick=D-0739-16399/);
          await page.reload();
          await settle();
          await has("D-0739-16399");
          await shot("Pyr-ID");
          await tap("#villageReturn");
          await check(mode, 4);
        } else {
          await has("2 Landing Road");
          await has("Explore Fenyr");
          await has("radio");
          assert.equal((await page.locator('[data-mode="halvi"]').count()) >= 2, true);
        }
      } else if (step === 1) {
        await has("1,380");
        await has("774");
      } else if (step === 2) {
        await has("Fenyr Nursing Station");
        assert.ok(await page.locator('#panel [data-pick="HF-055"]').count());
        assert.equal(await page.locator('#panel [data-door="HF-055"]').count(), 0);
      } else if (step === 3) {
        await has("240 m");
        await scrub("240 m");
        await shot("Fenyr-last-step");
      } else if (step === 4) {
        await has("201");
        await has("207");
        await tap('#panel [data-door="D-0901-16561"]');
        await has("D-0901-16561");
        await shot("Fenyr-classroom");
        await page.keyboard.press("Escape");
        await settle();
        await check(mode, 4);
      } else {
        await has("13.1 km");
        await has("Explore Pyr Island");
        await has("B04");
        await has("4 h 22 min");
        await tap('[data-weather="rain"]');
        await has("6 h 33 min");
        await scrub("13.1 km");
        await shot("Fenyr-rain");
      }
      await tap("#next");
    }
    await check(mode, 1);
    await tap("#country");
    assert.equal(new URL(page.url()).hash.split("?")[0], "#explore/1");
  }
  await go("#pyr/5");
  await tap('#panel [data-mode="halvi"]');
  assert.equal(new URL(page.url()).hash, "#halvi/1");
  await go("#fenyr/4?pick=D-0901-16561");
  await tap('#panel [data-pick="ST-0901.9"]');
  assert.equal(new URL(page.url()).hash, "#explore/1?pick=ST-0901.9");
  await has("Fenyr Primary");
  await tap('#panel [data-mode="fenyr"]');
  await check("fenyr", 1);
  await go("#pyr/1");
  // The keyboard target sits above the canvas with pointer-events disabled.
  // Click its map coordinates to exercise Leaflet's actual pointer hit testing.
  const town = page.locator('#markers [data-islander="LC-030310-07"]');
  const box = await town.boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await settle();
  assert.match(page.url(), /pick=LC-030310-07/);
  await has("Dolur");
  await tap("#villageReturn");
  await town.press("Enter");
  await settle();
  await has("Dolur");
  await tap("#villageReturn");
  await tap('#panel [data-islander="LC-030310-07"]');
  await has("Dolur");
  await tap("#villageReturn");
  await check("pyr", 1);
  await go("#fenyr/1");
  await tap('#panel [data-step="4"]');
  await check("fenyr", 5);
  await tap('#panel [data-mode="pyr"]');
  await check("pyr", 1);
  await go("#pyr/2?view=landing");
  await has("FR-02");
  await has("45.5 km");
  await has("32 m");
  assert.equal(await slider.count(), 0, "A fixed pier view must not play an invisible walk");
  await tap("#landing");
  assert.equal(await slider.count(), 1);
  await go("#pyr/4");
  await has("4 h");
  await tap('[data-weather="rain"]');
  await has("6 h 12 min");
  await go("#fenyr/2");
  await tap('#panel [data-pick="HF-055"]');
  await has("Approximate location");
  await has("No mapped entrance.");
  await go("#pyr/1?pick=D-0739-999999");
  await has("Pyr Island");
  assert.equal(new URL(page.url()).hash, "#pyr/1");
  for (const width of [690, 390, 350, 844]) {
    await page.setViewportSize({ width, height: width > 740 ? 390 : width === 690 ? 989 : 826 });
    for (const mode of ["pyr", "fenyr"]) {
      for (let i = 1; i <= 5; i++) {
        await go("#" + mode + "/" + i);
        await check(mode, i);
        if (width === 390 || i === 1) await shot(mode + i + "-" + width);
      }
    }
  }
  assert.deepEqual(errors, []);
  console.log(
    "Pyr and Fenyr offline. Ten stops, two service doors, weather, profiles, landings, Explore and four responsive layouts passed."
  );
} finally {
  if (errors.length) console.error(errors);
  await browser.close();
}
