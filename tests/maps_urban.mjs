// Test the same split comparison on the split site, portable map and live atlas.
import assert from "node:assert/strict";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
const [entry = "index.html", images] = process.argv.slice(2);
const url = pathToFileURL(resolve(entry)).href;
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
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (["warning", "error"].includes(m.type())) errors.push(m.text());
  });
  page.on("request", (r) => {
    if (!/^(file|blob|data):/.test(r.url())) errors.push("Network request");
  });
  const settle = async () => {
    await page.evaluate(
      () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))
    );
  };
  const click = async (selector) => {
    await page.locator(selector).first().click();
    await settle();
  };
  const shot = async (n) => {
    if (images) await page.screenshot({ path: resolve(images, n + ".png") });
  };
  const enter = async (hash) => {
    await page.goto(url + hash);
    await settle();
    await page.locator('body[data-ready="true"]').waitFor();
    await settle();
  };
  const panel = async () => (await page.locator("#panel").allInnerTexts())[0];
  const has = async (text) => assert.ok((await panel()).includes(text), "Missing " + text);
  const noOverflow = async () =>
    assert.ok(
      await page.evaluate(
        () =>
          ["#body", "#foot"].every((c) => {
            const el = document.querySelector(c);
            return !el || el.scrollWidth <= el.clientWidth + 1;
          }) && document.documentElement.scrollWidth <= window.innerWidth
      ),
      "Overflow " + page.url()
    );
  await enter("#navaro/1");
  await click("#openStreets");
  await has("Old Olive Road");
  assert.match(page.url(), /block=olive/);
  await noOverflow();
  // A canvas clip changes antialiasing slightly on sloping lines. Compare
  // both halves with their source image and bound the mean channel error.
  async function sample(key) {
    await page.evaluate((name) => {
      const c = document.querySelector("#surface");
      const clone = document.createElement("canvas");
      clone.width = c.width;
      clone.height = c.height;
      const ctx = clone.getContext("2d", { willReadFrequently: true });
      ctx.drawImage(c, 0, 0);
      window[name] = ctx.getImageData(0, 0, c.width, c.height).data;
    }, key);
  }
  async function difference(expected, actual, side) {
    return page.evaluate(
      ([a, b, side]) => {
        const c = document.querySelector("#surface");
        let sum = 0,
          n = 0;
        for (let y = 100; y < c.height * 0.75; y++)
          for (let x = 510; x < c.width - 110; x++) {
            if (side === "left" ? x >= 800 : x <= 1020) continue;
            const i = (y * c.width + x) * 4;
            for (let j = i; j < i + 3; j++) {
              sum += Math.abs(window[a][j] - window[b][j]);
              n++;
            }
          }
        return sum / n;
      },
      [expected, actual, side]
    );
  }
  await click('[data-layout="proposed"]');
  await sample("newPlan");
  await shot("Olive");
  await click('[data-layout="register"]');
  await sample("oldPlan");
  await shot("Original");
  for (const side of ["left", "right"]) assert.ok((await difference("oldPlan", "newPlan", side)) > 10);
  await click('[data-layout="compare"]');
  await page.locator("#streetDivider").waitFor();
  await sample("splitPlan");
  await shot("Split");
  assert.ok((await difference("oldPlan", "splitPlan", "left")) < 0.15, "Left side uses register");
  assert.ok((await difference("newPlan", "splitPlan", "right")) < 0.15, "Right side uses proposal");
  const divider = page.locator("#streetDivider");
  await divider.focus();
  await page.keyboard.press("ArrowRight");
  assert.ok(+(await divider.inputValue()) > 50);
  await divider.press("Home");
  await settle();
  await sample("rightOnly");
  assert.ok((await difference("newPlan", "rightOnly", "left")) < 0.15);
  await divider.press("End");
  await settle();
  await sample("leftOnly");
  assert.ok((await difference("oldPlan", "leftOnly", "right")) < 0.15);
  await page.reload();
  await page.locator('body[data-ready="true"]').waitFor();
  await settle();
  await has("Old Olive Road");
  assert.ok(await divider.isVisible());
  const grip = await page.locator("#streetRule b").boundingBox();
  await page.mouse.move(grip.x + grip.width / 2, grip.y + grip.height / 2);
  await page.mouse.down();
  await page.mouse.move(grip.x + grip.width / 2 + 175, grip.y + grip.height / 2, { steps: 5 });
  await page.mouse.up();
  await settle();
  assert.ok(+(await divider.inputValue()) >= 65, "The handle follows the pointer");
  await click('[data-layout="proposed"]');
  for (const key of ["quay", "civic", "garden", "court", "hill", "olive"]) {
    await click('[data-block="' + key + '"]');
    await noOverflow();
    assert.match(page.url(), new RegExp("block=" + key));
    await shot("Block-" + key);
    if (key === "garden" || key === "court") {
      const pixels = await page.evaluate((key) => {
        const src = document.querySelector("#surface");
        const copy = document.createElement("canvas");
        copy.width = src.width;
        copy.height = src.height;
        const ctx = copy.getContext("2d", { willReadFrequently: true });
        ctx.drawImage(src, 0, 0);
        const a = ctx.getImageData(410, 40, 910, 660).data;
        const colours = key === "garden" ? [0xbdd29f, 0x9dbd8c, 0xccce93] : [0xd7ae80, 0xeed4ad];
        let count = 0;
        for (let i = 0; i < a.length; i += 4)
          if (colours.includes((a[i] << 16) + (a[i + 1] << 8) + a[i + 2])) count++;
        return count;
      }, key);
      assert.ok(pixels > 180, key + " has visible interior garden or landing detail");
    }
  }
  await click('[data-buildings="flat"]');
  await shot("Plan");
  await click('[data-base="aerial"]');
  await shot("Aerial");
  await click('[data-base="map"]');
  await click('[data-buildings="raised"]');
  await enter("#navaro/1?block=olive&pick=D-0649-15178");
  await has("D-0649-15178");
  await click('[data-layout="register"]');
  await has("D-0649-15178");
  await click("#cityReturn");
  await has("Old Olive Road");
  await enter("#navaro/3?pick=D-0649-282372");
  await has("Courtyard house");
  await has("Grove Way");
  await has("735 m west");
  await shot("Grove");
  await page.mouse.move(1100, 465);
  await page.mouse.down();
  await page.mouse.move(465, 465, { steps: 10 });
  await page.mouse.up();
  await page.locator("#returnToDoor").waitFor();
  await click("#returnToDoor");
  await page.locator("#returnToDoor").waitFor({ state: "hidden" });
  await click('[data-pick="ST-0649.27897"]');
  assert.match(page.url(), /#explore/);
  assert.doesNotMatch(page.url(), /layout|block/);
  await enter("#explore/1?pick=ST-0649.5519");
  await has("Registered address");
  await has("660 m west of the town centre");
  assert.doesNotMatch(await page.locator("#panel h2").textContent(), /660 m west/);
  await enter("#explore/1?pick=ST-0649.11424");
  await has("1 Mango Place");
  await has("11 m · Designed approach");
  await click('[data-layout="register"]');
  await has("76 m · Mapped approach");
  await enter("#explore/1?pick=ST-0649.19721");
  await has("4 m · Designed approach");
  await has("Show registered approach");
  await click('[data-layout="register"]');
  await has("2,591 m · Mapped approach");
  await click('[data-layout="proposed"]');
  await has("The entrance stays in place");
  for (const [id, address, designed, registered] of [
    ["ST-0649.35801", "6 Old Coral Terrace", "11", "2,141"],
    ["ST-0012.14959", "3 Coffee Drive", "9", "639"],
  ]) {
    await enter("#explore/1?pick=" + id);
    await has(address);
    await has(designed + " m · Designed approach");
    await click('[data-layout="register"]');
    await has(registered + " m · Mapped approach");
    await click('[data-layout="proposed"]');
    await has(designed + " m · Designed approach");
  }
  await enter("#explore/1?pick=ST-0649.2217");
  await has("5 m · Designed approach");
  await click('[data-layout="register"]');
  await has("280 m · Mapped approach");
  await click('[data-layout="proposed"]');
  await click('.cityEntry[data-door="D-0649-15178"]');
  await has("10 Old Wind Mews");
  assert.equal(
    await page.locator('[data-layout="proposed"]').getAttribute("aria-pressed"),
    "true",
    "Opening a block keeps the street design from Places"
  );
  const moved = "This building has a different registered position.";
  await has(moved);
  await click('[data-layout="register"]');
  assert.equal(await page.locator('[data-layout="register"]').getAttribute("aria-pressed"), "true");
  assert.ok(!(await page.locator("#panel").textContent()).includes(moved));
  await click('[data-layout="proposed"]');
  await has(moved);
  for (const width of [690, 390, 350]) {
    await page.setViewportSize({ width, height: width > 400 ? 989 : 805 });
    await enter("#navaro/1?block=olive&layout=compare");
    await divider.waitFor();
    await noOverflow();
    await shot("Split-" + width);
    await click('[data-layout="proposed"]');
    await noOverflow();
    await shot("Olive-" + width);
    assert.ok(
      await page
        .locator("#scale")
        .evaluate((s) => parseFloat(s.style.width) / parseFloat(s.textContent) >= 2.15),
      "Phone shows façades at first zoom"
    );
  }
  assert.deepEqual(errors, []);
  console.log(
    "Navaro streets offline. Six sites, split pixels, keyboard, register isolation and responsive views passed."
  );
} finally {
  await browser.close();
}
