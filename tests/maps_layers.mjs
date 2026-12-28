// Exercise the real map without any network, including the shared HTML file.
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
  page.setDefaultTimeout(5200);
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (["error", "warning"].includes(m.type())) errors.push(m.text());
  });
  page.on("request", (r) => {
    if (!/^(file|data|blob):/.test(r.url())) errors.push("external request");
  });
  const hit = (s) => page.locator(s).first().click();
  const text = async (s) =>
    assert.ok((await page.locator("#panel").textContent()).includes(s), "Missing " + s);
  const check = async (level, style) => {
    await page.waitForSelector(
      'body[data-level="' + level + '"][data-theme="' + style + '"][data-ready=true]',
      { state: "attached" }
    );
    assert.ok(
      await page.evaluate(
        () =>
          document.documentElement.scrollWidth <= innerWidth &&
          document.querySelector("#body").scrollWidth <= document.querySelector("#body").clientWidth + 1
      )
    );
  };
  const shot = async (name) => {
    if (shots) await page.screenshot({ path: resolve(shots, name + ".png") });
  };
  const open = async (layer) => {
    await page.goto(url + "#explore/1?layer=" + layer);
    await page.locator("#layerSelect").waitFor();
  };
  const choose = async (layer) => {
    await page.selectOption("#layerSelect", layer);
  };
  const marker = async (id) => {
    const box = await page
      .locator('#markers button[data-pick="' + id + '"]')
      .first()
      .boundingBox();
    assert.ok(box);
    const x = box.x + box.width / 2,
      y = box.y + box.height / 2;
    await page.mouse.move(x, y);
    await page.locator("#mapTip").waitFor();
    await page.mouse.click(x, y);
    await page.mouse.move(4, 4);
  };
  await page.goto(url);
  await hit('[data-layer="older"]');
  await check("district", "older");
  await text("91,283");
  await text("6.9%");
  await text("Districts");
  assert.equal(await page.locator("#areaList [data-pick]").count(), 12);
  await shot("Age");
  await hit('[data-measure="people"]');
  await check("district", "people");
  await text("25,079");
  await shot("People");
  await page.fill("#search", "4 Orchard Lane Marindi");
  await hit("#results [data-pick]");
  await check("street", "people");
  await text("4,324");
  await text("Settlement total");
  await hit("#country");
  await check("district", "people");
  await page.mouse.move(2, 2);

  await page.reload();
  await check("district", "people");
  await hit('[data-measure="share"]');
  await check("district", "older");
  await marker("XS-0202");
  await check("commune", "older");
  await text("13,275");
  await text("194,400");
  await text("Communes");
  assert.equal(await page.locator("#areaList [data-pick]").count(), 8);
  await shot("Communes");
  const levelLabel = (id) =>
    page
      .locator('#markers button[data-pick="' + id + '"]')
      .first()
      .boundingBox();
  const here = await levelLabel("XS-020205");
  await choose("access");
  await check("commune", "access");
  assert.match(page.url(), /pick=XS-0202/);
  assert.deepEqual(await levelLabel("XS-020205"), here);
  await choose("older");
  await check("commune", "older");
  assert.deepEqual(await levelLabel("XS-020205"), here);

  await hit('#areaList [data-pick="XS-020205"]');
  await check("settlement", "older");
  await text("Settlements");
  await shot("Settlements");
  await hit('#areaList [data-pick="ST-0516"]');
  await text("62,800");
  await text("4,324");
  await hit("#all");
  assert.match(page.url(), /pick=XS-020205/);
  await check("settlement", "older");
  await hit("#all");
  await check("commune", "older");
  await text("194,400");
  await hit("#country");
  await check("district", "older");
  await text("91,283");
  await hit("#plus");
  await check("commune", "older");
  await page.keyboard.press("+");
  await page.keyboard.press("+");
  await check("settlement", "older");
  await hit("#country");
  await check("district", "older");
  await choose("access");
  await check("district", "access");
  await text("845,416");
  await text("64.1%");
  await shot("Access");
  const surface = () => page.locator("#surface").screenshot();
  const rain = await surface();
  await hit("#delay");
  await text("773,729");
  assert.notDeepEqual(await surface(), rain);
  await hit('[data-weather="dry"]');
  await text("1,058,380");
  await hit('[data-weather="rain"]');
  await text("773,729");
  await hit("#delay");
  await text("845,416");
  await hit('[data-view="times"]');
  await check("district", "times");
  await text("60–120");
  await shot("Travel");
  const stopLocations = await page
    .locator('#markers [data-pick^="stop."]')
    .evaluateAll((buttons) => buttons.map((b) => [b.offsetLeft, b.offsetTop]));
  assert.equal(stopLocations.length, 13);
  for (const [i, [x, y]] of stopLocations.entries())
    for (const [u, v] of stopLocations.slice(i + 1)) {
      assert.ok(Math.hypot(u - x, v - y) >= 21, "Hospital stops overlap");
    }
  await marker("stop.HF-213");
  await text("Hospitals using this stop");
  await hit("#country");
  await check("district", "times");
  await hit('[data-view="auto"]');
  await check("district", "access");
  await hit('#areaList [data-pick="XS-0202"]');
  await check("commune", "access");
  await hit('#areaList [data-pick="XS-020205"]');
  await check("settlement", "times");
  await shot("Network");
  await page.fill("#search", "4 Orchard Lane Marindi");
  await hit("#results [data-pick]");
  await check("street", "times");
  await text("4 Orchard Lane");
  await text("≤15 min");
  await shot("Door");
  await hit("#country");
  await check("district", "access");
  for (const layer of ["health", "civil", "markets", "cash", "schools"]) {
    await choose(layer);
    await check("district", "directory");
    await text("directory entries");
    if (layer === "markets") {
      await text("43 proposed");
      await text("1 established");
    }
    if (layer === "health") {
      await shot("Health");
      await marker("XS-0202");
      await check("commune", "directory");
      await hit("#country");
      await check("district", "directory");
    }
  }
  // A mapped bank and its street address have the same coordinates.
  // The visible ATM must beat the underlying anonymous door in the hit test.
  await open("cash&weather=rain&pick=BK-001");
  await check("street", "directory");
  await text("Marindi Community Bank");
  await marker("AT-002");
  await text("Marindi Market Hall ATM");
  assert.match(page.url(), /pick=AT-002/);
  await shot("Cash");
  await marker("BK-001");
  await text("Marindi Community Bank");
  assert.match(page.url(), /pick=BK-001/);
  await hit("#country");
  await check("district", "directory");
  await choose("places");
  await check("district", "base");
  await hit('[data-mode="halvi"]');
  // The weather choice follows the presenter into the journey.
  await text("11:58");
  await hit('[data-weather="dry"]');
  await text("17:57");
  await hit('[data-mode="nela"]');
  await text("4 Orchard Lane");
  // Finishing a dismissal later can replace the next #demos navigation.
  // Read the URL in the same event as the close, before navigating again.
  await page.goto(url + "#demos");
  await page.locator("#demos").waitFor();
  const dismissed = await page.locator("#demos form button").evaluate((button) => {
    button.click();
    return [button.closest("dialog").open, location.hash];
  });
  assert.deepEqual(dismissed, [false, "#explore/1"]);
  await page.goto(url + "#demos");
  await page.locator("#demos").waitFor();
  if (await page.locator("#filters").isVisible()) await hit('#filters [aria-controls="group-0"]');
  await hit('#demos a[href="#explore/1?layer=older"]');
  await check("district", "older");
  await text("91,283");
  for (const [width, height] of [
    [689, 989],
    [390, 844],
    [360, 740],
    [320, 568],
  ]) {
    await page.setViewportSize({ width, height });
    await open("older");
    await check("district", "older");
    // CSS reflows before the map has invalidated its previous viewport.
    await page.waitForFunction(() => {
      const canvas = document.querySelector("#surface");
      return (
        canvas.width === Math.round(innerWidth * Math.min(devicePixelRatio, 2)) &&
        document.querySelector("#panel").getBoundingClientRect().width >= innerWidth - 2
      );
    });
    await shot("Age-" + width);
    const key = await page.locator("#mapKey").boundingBox();
    assert.ok(key && key.y + key.height <= height, "Key out of view");
    await hit("#plus");
    await check("commune", "older");
    await hit("#minus");
    await check("district", "older");
    await choose("access");
    await check("district", "access");
    await shot("Access-" + width);
    const legendVisible = async (selector) => {
      const clip = await page.locator(selector).boundingBox();
      assert.ok(clip && clip.y + clip.height <= height, "Hidden " + selector + " at " + width);
    };
    await legendVisible("#mapKey .ticks");
    await hit('[data-view="times"]');
    await check("district", "times");
    await legendVisible("#mapKey .bands");
    await shot("Times-" + width);
    await hit('[data-view="auto"]');
    await check("district", "access");
    await hit("#plus");
    await hit("#plus");
    await hit("#plus");
    await check("settlement", "times");
  }
  assert.deepEqual(errors, []);
  console.log(
    "Passed demographic areas and counts, road and door times, five service directories, story switching and phone zoom."
  );
} finally {
  await browser.close();
}
