import assert from "node:assert/strict";
import { resolve, join } from "node:path";
import { access } from "node:fs/promises";
import { pathToFileURL } from "node:url";
const file = resolve(process.argv[2] || "data/baseline-options/index.html");
await access(file);
const { chromium } = await import(
  process.env.SOLMARA_PLAYWRIGHT || "playwright"
);
const browser = await chromium.launch({ channel: "chromium" });
const page = await browser.newPage({ offline: true });
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("request", (r) => {
  if (/^https?:/.test(r.url())) errors.push(r.url());
});
page.on("requestfailed", (r) => errors.push(r.url()));
page.on("console", (m) => {
  if (m.type() === "error") errors.push(m.text());
});
const loc = (s) => page.locator(s);
const url = pathToFileURL(file).href;
const read = async (s) => loc(s).innerText();
const choose = async (id, value) => loc("#" + id).selectOption(value);
async function shot(name) {
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
    name,
  );
  assert.deepEqual(errors, []);
  if (process.env.SOLMARA_VIEWS)
    await page.screenshot({
      path: join(process.env.SOLMARA_VIEWS, name + ".png"),
      fullPage: true,
    });
}
page.setDefaultTimeout(4500);
try {
  for (const width of [1350, 320]) {
    await page.setViewportSize({ width, height: 930 });
    await page.goto(url + "#demo");
    await page.waitForSelector("#exercise");
    for (const choice of [
      "walk",
      "cash",
      "school",
      "counter",
      "water",
      "storm",
    ]) {
      await choose("exercise", choice);
      assert.equal(await loc("#answer").isVisible(), false);
      await loc("#reveal").click();
      assert.equal(await loc("#answer").isVisible(), true);
      assert.equal(await loc("#answer tbody tr").count(), 3);
    }
    await shot("demo" + width);
    await page.goto(url + "#storm");
    await page.waitForSelector("#roster");
    assert.equal(await loc("#map [data-place]").count(), 415);
    assert.match(await read("#value"), /226,925/);
    await shot("storm" + width);
    await choose("floor", "0.001");
    assert.match(await read("#value"), /89,064/);
    await choose("floor", "0.000975");
    await choose("roster", "all");
    assert.match(await read("#value"), /89,064/);
    await choose("town", "ST-0012");
    assert.match(await read("#detail"), /Eastmere/);
    await loc('a[href="#walk"]').click();
    await loc("#trace").waitFor();
    assert.match(await read("#result"), /15:31:15/);
    assert.match(await read("#result"), /15:25:17/);
    await shot("walk" + width);

    await page.goto(url + "#walk/response/chair/alt");
    await page.waitForFunction(
      () => document.querySelector("#case").value === "response/chair/alt",
    );
    assert.match(await read("#result"), /Fioreta/);
    assert.match(await read("#result"), /No itinerary/);
    await shot("chair" + width);
    for (const key of [
      "reach",
      "register",
      "school",
      "people",
      "water",
      "land",
      "risk",
      "files",
    ]) {
      await loc('nav a[href="#' + key + '"]').click();
      await page.waitForFunction(
        (k) => document.querySelector("main").dataset.view === k,
        key,
      );
      await shot(key + width);
      if (key === "school") {
        for (const [seats, winner] of [
          [200, "District"],
          [201, "National"],
          [249, "National"],
          [250, "District"],
        ]) {
          await loc("#seats").fill(String(seats));
          assert.match(await read("#winner"), new RegExp(winner));
        }
      }
      if (key === "reach") assert.match(await read("#value"), /611,039/);
      if (key === "register") assert.match(await read("#result"), /240/);
      if (key === "people") {
        await choose("area", "XS-040204");
        assert.match(await read("#result"), /75,384/);
      }
    }
  }
  assert.deepEqual(errors, []);
  console.log(
    "Both widths, 415 mapped places, scenario switches, arrival times, deep links, cohort and school comparisons passed offline.",
  );
} finally {
  await browser.close();
}
