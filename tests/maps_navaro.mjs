// Smoke-test the same capital in a split site, research installation or single HTML file.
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
  page.setDefaultTimeout(5600);
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (["error", "warning"].includes(m.type())) errors.push(m.text());
  });
  const requests = [];
  page.on("request", (r) => {
    if (!/^(file|data|blob):/.test(r.url())) errors.push("external request");
    if (r.url().includes("maps/tiles")) requests.push(new URL(r.url()).pathname.split("/").at(-1));
  });
  const click = async (target) => page.locator(target).first().click();
  const shot = async (name) => {
    if (shots) await page.screenshot({ path: resolve(shots, name + ".png") });
  };
  const expectText = async (text) =>
    assert.ok((await page.locator("#panel").textContent()).includes(text), "Missing " + text);
  async function check(step, name) {
    await page
      .locator('body[data-ready="true"] #panel [data-city-page="' + step + '"]')
      .waitFor({ state: "attached" });
    await expectText(name);
    assert.ok(
      await page.evaluate(() => {
        const body = document.querySelector("#body");
        const bar = document.querySelector("#foot");
        return (
          document.documentElement.scrollWidth <= innerWidth &&
          body.scrollWidth <= body.clientWidth + 1 &&
          (!bar || bar.scrollWidth <= bar.clientWidth + 1) &&
          document.querySelector("#panel").getBoundingClientRect().bottom <= innerHeight + 1
        );
      }),
      "Overflow on " + step
    );
    assert.equal(new URL(page.url()).hash.split("?")[0], "#navaro/" + step);
  }
  await page.goto(url);
  await page.locator('body[data-ready="true"]').waitFor();
  assert.ok(!requests.includes("ST-0649.js"));
  assert.equal(await page.locator('#panel [data-mode="navaro"]').count(), 1, "Capital missing from Explore");
  await click('#panel [data-mode="navaro"]');
  await check(1, "247,200");
  assert.equal(await page.locator("#panel [data-neighbourhood]").count(), 5);
  await expectText("68,667");
  await shot("Navaro");
  assert.ok(
    await page.locator('#panel [data-extent="commune"]').count(),
    "Distinguish Navaro city from the commune"
  );
  await expectText("18,242");
  const checkRate = async (count) => {
    const card = page.locator("#panel .cityRate");
    assert.ok((await card.textContent()).includes(count + " unregistered"));
    const bounds = await card.boundingBox();
    assert.ok(
      bounds.y + bounds.height <= (await page.locator("#foot").boundingBox()).y,
      "Keep the under-five comparison visible across all three scales"
    );
  };
  await checkRate("524");
  for (const [extent, people, under5, registered] of [
    ["commune", "262,200", "19,884", "19,329"],
    ["district", "307,800", "23,732", "22,939"],
  ]) {
    await click('#panel [data-extent="' + extent + '"]');
    await check(1, people);
    await expectText(under5);
    await expectText(registered);
    await checkRate(extent === "commune" ? "555" : "793");
    assert.ok(page.url().endsWith("?extent=" + extent));
    await shot("Navaro-" + extent);
    await page.goto(url + "#navaro/1");
    await check(1, "247,200");
    await page.goto(url + "#navaro/1?extent=" + extent);
    await check(1, registered);
  }
  await click('#panel [data-extent="city"]');
  await check(1, "247,200");
  await click("#next");
  await check(2, "50 Old Myrtle Grove");
  await expectText("25 flats");
  await shot("Navaro-Port");
  // Labels have keyboard equivalents in #markers. Pointer hits pass through to the map canvas.
  const box = await page.locator('#markers [data-door="D-0649-15062"]').boundingBox();
  assert.ok(box);
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await check(2, "D-0649-15062");
  assert.match(page.url(), /pick=D-0649-15062/);
  await shot("Navaro-Block");
  // Select the neighbouring raised block and verify it links back to a real door.
  const neighbor = page.locator("#map");
  await neighbor.hover({ position: { x: 1100, y: 450 } });
  const tooltip = await page.locator("#mapTip").textContent();
  await neighbor.click({ position: { x: 1100, y: 450 } });
  await page.waitForFunction(
    () => location.hash.includes("pick=D-0649-") && !location.hash.includes("15062")
  );
  const picked = new URLSearchParams(new URL(page.url()).hash.split("?")[1]).get("pick");
  await expectText(picked);
  const neighborName = await page.locator("#panel h1").textContent();
  await page.goto(url + "#navaro/2?pick=D-0649-15062");
  await check(2, "D-0649-15062");
  await click('[data-buildings="flat"]');
  assert.match(page.url(), /buildings=flat/);
  await page.reload();
  await check(2, "D-0649-15062");
  assert.equal(await page.locator('[data-buildings="flat"]').first().getAttribute("aria-pressed"), "true");
  await click('[data-buildings="raised"]');
  await click("#cityReturn");
  await check(2, "50 Old Myrtle Grove");
  await page.keyboard.press("ArrowRight");
  await check(3, "Civil registration");
  await expectText("19,329");
  await shot("Navaro-Civic");
  await click("[data-show-commune]");
  await check(1, "19,884");
  await page.goto(url + "#navaro/3");
  await check(3, "Civil registration");
  await click("#next");
  await check(4, "Delmira");
  await expectText("16 min 40 s");
  await expectText("1.23 km");
  await shot("Navaro-Walk");
  await click("#walkPlay");
  await page.waitForFunction(() => +document.querySelector("#walkScrub").value > 0);
  await click("#walkPlay");
  await page.locator("#walkScrub").focus();
  await page.keyboard.press("End");
  assert.equal(await page.inputValue("#walkScrub"), "100");
  await click("#next");
  await check(5, "Referral Hospital");
  await shot("Navaro-Hospital");
  await click("#next");
  await check(6, "12 shelters");
  await shot("Navaro-Shelter");
  await click('[data-phase="recovery"]');
  await check(6, "6 shelters");
  await page.reload();
  await check(6, "6 shelters");
  await expectText("Transitional shelter");
  await shot("Navaro-Recovery");
  await click('[data-phase="closed"]');
  await check(6, "01 Oct 2026");
  await click("#next");
  await check(7, "2 Kite Court");
  await shot("Navaro-Coast");
  await click("#next");
  await check(8, "7 Customs Lane");
  await expectText("2 Elm Lane");
  await expectText("2 Garden Lane");
  await shot("Navaro-West");
  await click('#panel [data-door="D-0649-198873"]');
  await check(8, "16 Nutmeg Drive");
  await shot("Navaro-Shop");
  await click("#cityReturn");
  await click("#next");
  await check(1, "Navaro");
  assert.equal(
    requests.filter((r) => r === "ST-0649.js").length,
    requests.filter((r) => r === "overview.js").length
  );
  assert.ok(requests.filter((r) => r === "ST-0649.js").length <= 3);
  assert.ok(!requests.includes("addresses.js"));
  await click('nav [data-mode="explore"]');
  await page.locator("#search").fill("7 Customs Lane");
  await click('#results [data-city="7"]');
  await check(8, "7 Customs Lane");
  await page.goto(url + "#explore/1?pick=ST-0649");
  await click('#panel [data-mode="navaro"]');
  await check(1, "Port centre");
  await page.goto(url + "#navaro/4?pick=D-0516-10584");
  await check(4, "Delmira");
  assert.doesNotMatch(page.url(), /pick=/);
  assert.match(await page.locator("#toast").textContent(), /unavailable/);
  await page.goto(url + "#navaro/1");
  await check(1, "Navaro");
  assert.ok(await page.locator("#toast").isHidden(), "Earlier address error still covers the new view");
  await page.goto(url + "#navaro/5?delay=1");
  await check(5, "199,392");
  await click("[data-city-access]");
  await page.locator("#panel #layerSelect").waitFor();
  assert.doesNotMatch(page.url(), /delay=/);
  await expectText("199,392");
  const markerIssues = [];
  for (const [width, height] of [
    [390, 844],
    [320, 568],
    [844, 390],
  ]) {
    await page.setViewportSize({ width, height });
    await page.waitForFunction(() => document.querySelector("#surface").width === innerWidth);
    await page.goto(url + "#navaro/1");
    await check(1, "Navaro");
    await shot("Navaro-" + width);
    await click('#panel [data-extent="district"]');
    await check(1, "307,800");
    await click('#panel [data-extent="city"]');
    await check(1, "247,200");
    const count = await page.locator("#markers [data-city]").count();
    if (count !== 5) markerIssues.push([width, count]);
    await click('#panel [data-neighbourhood="0"]');
    for (const [i, name] of [
      "50 Old Myrtle Grove",
      "Civil registration",
      "Delmira",
      "Referral Hospital",
      "12 shelters",
      "2 Kite Court",
      "7 Customs Lane",
    ].entries()) {
      await check(i + 2, name);
      if (i + 2 === 4 || i + 2 === 5) {
        const labelCount = await page.locator("#markers [data-door]").count();
        assert.equal(labelCount, 2, "Both endpoints visible at " + width + "px on step " + (i + 2));
      }
      if (width === 390) await shot("Navaro-Phone-" + (i + 2));
      await click("#next");
    }
    await check(1, "Navaro");
  }
  await page.setViewportSize({ width: 1440, height: 910 });
  await page.waitForFunction(() => document.querySelector("#surface").width === innerWidth);
  await page.locator("#search").fill("4 Finch Road Navaro");
  await click('#results [data-pick="ST-0649.7315"]');
  await page.locator('body[data-ready="true"] #panel h2').waitFor();
  assert.equal(
    await page.locator('#panel [data-door="D-0649-213157"]').count(),
    1,
    "Missing direct address link"
  );
  await click('#panel [data-door="D-0649-213157"]');
  await check(1, "4 Finch Road");
  await expectText("D-0649-213157");
  await page.reload();
  await check(1, "D-0649-213157");
  await click('#panel [data-pick="ST-0649.7315"]');
  await page.locator("#panel h2").waitFor();
  await expectText("4 Finch Road");
  assert.ok(
    tooltip.includes(neighborName),
    "Hover and picked door must agree. Saw " + tooltip + " for " + neighborName
  );
  assert.deepEqual(markerIssues, []);
  assert.deepEqual(errors, []);
  console.log(
    "Navaro offline · eight stops, five neighbourhoods, walk playback, shelter dates, door links and four viewports passed."
  );
} finally {
  await browser.close();
}
