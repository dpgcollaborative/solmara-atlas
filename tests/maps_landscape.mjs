// Exercise a free pan at the same scale as the phone report, with no search
// or guide selected. Keep street data in flight to exercise a cold connection.
import assert from "node:assert/strict";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
const [entry, shots] = process.argv.slice(2);
const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT || "playwright");
const browser = await chromium.launch({ channel: "chromium" });
const url = new URL(entry, pathToFileURL(process.cwd() + "/"));
try {
  const page = await browser.newPage({
    offline: url.protocol === "file:",
    reducedMotion: "reduce",
    viewport: { width: 393, height: 677 },
    deviceScaleFactor: 1.5,
    hasTouch: true,
  });
  const errors = [],
    tiles = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (["warning", "error"].includes(m.type())) errors.push(m.text());
  });
  page.on("requestfailed", (r) => errors.push(r.failure().errorText));
  page.on("request", (r) => {
    if (/\/maps\/(tiles|street)\//.test(r.url())) tiles.push(new URL(r.url()).pathname.split("/").at(-1));
  });
  await page.addInitScript(() => {
    let leaf,
      hooked = false;
    const create = document.createElement;
    window.sheets = 0;
    document.createElement = function (tag, ...rest) {
      if (tag === "canvas") window.sheets++;
      return create.call(this, tag, ...rest);
    };
    Object.defineProperty(window, "L", {
      configurable: true,
      set(v) {
        leaf = v;
      },
      get() {
        if (leaf?.Map && !hooked) {
          hooked = true;
          leaf.Map.addInitHook(function () {
            window.camera = this;
          });
        }
        return leaf;
      },
    });
    const append = Element.prototype.appendChild;
    Element.prototype.appendChild = function (node) {
      if (window.rejectNew && /\/ST-0649-\d+\.js/.test(node.src || "")) {
        queueMicrotask(() => node.onerror());
        return node;
      }
      if (/\/ST-0649(-base)?\.js/.test(node.src || "")) {
        window.releaseTile = () => append.call(this, node);
        return node;
      }
      return append.call(this, node);
    };
  });
  const ready = () => page.locator("body[data-ready=true]").waitFor({ timeout: 15000 });
  const refined = () => page.locator("body[data-refined=true]").waitFor({ timeout: 15000 });
  const shot = async (n) => {
    if (shots) await page.screenshot({ path: resolve(shots, n + ".png") });
  };
  const frame = async (scale, x = 407796, y = 8881308, px = 143, py = 256) => {
    await page.evaluate(
      ([s, x, y, px, py]) => {
        const size = window.camera.getSize();
        window.camera.setView([y - (size.y / 2 - py) / s, x + (size.x / 2 - px) / s], Math.log2(s), {
          animate: false,
        });
        return new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r())));
      },
      [scale, x, y, px, py]
    );
    assert.deepEqual(errors, []);
  };
  // Count neutral built-up ground, blue-grey streets, dark roof marks
  // and the lighter tan footprints visible at street scale independently.
  async function inkIn(rect) {
    return page.evaluate((rect) => {
      const c = document.querySelector("#surface");
      const [x, y, w, h] = rect.map((n) => Math.round(n * devicePixelRatio));
      const sample = new OffscreenCanvas(w, h).getContext("2d", { willReadFrequently: true });
      sample.drawImage(c, -x, -y);
      const data = sample.getImageData(0, 0, w, h).data;
      const ink = { area: w * h, summit: 0, town: 0, roads: 0, roofs: 0, footprints: 0 };
      for (let i = 0; i < data.length; i += 4) {
        const [r, g, b] = [data[i], data[i + 1], data[i + 2]];
        if (r === 115 && g === 83 && b === 61) ink.summit++;
        if (r > 216 && g > 220 && b > 218 && Math.max(r, g, b) - Math.min(r, g, b) < 13) ink.town++;
        if (r < 220 && b - r > 6 && g > r && b > 160) ink.roads++;
        if ((r > 125 && r < 211 && r - g > 21 && g - b > 10) || (r === 217 && g === 192 && b === 163))
          ink.roofs++;
        if (r > 170 && r < 233 && r - g > 6 && g - b > 9) ink.footprints++;
      }
      return ink;
    }, rect);
  }
  await page.goto(url.href);
  await ready();
  await frame(0.055);
  await refined();
  await shot("navaro");
  const block = [18, 121, 152, 78];
  const overview = async (rect, place) => {
    const { town, roads, roofs, area } = await inkIn(rect);
    assert.ok(town > area * 0.22, place + " lost its built-up area " + town / area);
    assert.ok(roads > area * 0.025, place + " lost its streets " + roads / area);
    assert.ok(roads > roofs * 3, place + " roofs dominate streets " + [roads, roofs]);
    return [town, roads, roofs];
  };
  const capital = await overview(block, "Navaro");
  assert.equal(await page.locator("#mapCaption").textContent(), "1 km");
  assert.equal(await page.locator("body").getAttribute("data-detail"), "false");
  assert.match(
    (await page.locator("body").getAttribute("data-towns")) || "",
    /\bST-0649\b/,
    "Navaro must be present in Explore before its street file loads"
  );
  for (const s of [0.019, 0.039, 0.08, 0.114]) {
    await frame(s);
    assert.ok((await page.locator("body").getAttribute("data-towns")).includes("ST-0649"));
  }
  assert.deepEqual(
    tiles.filter((name) => !/^detail-[\w-]+\.js$/.test(name)),
    ["overview.js"]
  );
  await frame(0.14, 406600, 8882140, 190, 154);
  assert.ok((await page.locator("body").getAttribute("data-towns")).includes("ST-0649"));
  if (!(await page.evaluate(() => !!window.releaseTile))) {
    assert.ok(!tiles.includes("ST-0649.js"));
    await frame(0.45, 406600, 8882140, 190, 154);
  }
  await page.waitForFunction(() => !!window.releaseTile, undefined, { timeout: 4000 });
  assert.ok((await page.locator("body").getAttribute("data-towns")).includes("ST-0649"));
  await shot("pending");
  // At the next scale, count muted tan footprints on both sides of the handoff.
  const onHold = (await inkIn(block)).footprints;
  assert.ok(onHold > 600, "Blank during a slow street request");
  await page.evaluate(() => window.releaseTile());
  await ready();
  assert.equal(await page.locator("body").getAttribute("data-detail"), "true");
  await shot("streets");
  const loaded = (await inkIn(block)).footprints;
  assert.ok(
    loaded > 600 && Math.abs(loaded / onHold - 1) < 0.7,
    "Unstable density at the street handoff " + [loaded, onHold]
  );
  await page.evaluate(() => (window.rejectNew = true));
  await frame(0.45, 408600, 8881440, 190, 154);
  await page.locator("#retryStreet").waitFor({ timeout: 4000 });
  await frame(0.45, 406600, 8882140, 190, 154);
  await ready();
  assert.equal(
    await page.locator("body").getAttribute("data-detail"),
    "true",
    "Previously loaded windows remain available"
  );
  assert.ok(await page.locator("#retryStreet").isHidden());
  assert.ok(!tiles.includes("ST-0649.js"));
  await frame(0.055);
  await ready();
  await refined();
  assert.ok(!tiles.includes("detail-contours.js"), "Coastal Navaro should not need highland contours");
  await shot("return");
  assert.deepEqual(await overview(block, "Navaro return"), capital, "Warm and cold camera differ");
  assert.ok((await page.locator("body").getAttribute("data-towns")).includes("ST-0649"));
  // At the same physical map scale, a small village should not switch to
  // individually painted houses while the neighbouring city stays quiet.
  for (const [name, x, y, id] of [
    ["Hesga", 344376, 8830935, "LC-030101-07"],
    ["Dolva", 346000, 8829020, "LC-030104-02"],
  ]) {
    await frame(0.1875, x, y, 190, 156);
    await ready();
    await refined();
    assert.equal(await page.locator("#mapCaption").textContent(), "200 m");
    await overview([152, 126, 76, 60], name);
    assert.ok(!tiles.includes(id + ".js"), "Fetched every address in " + name);
    await shot(name.toLowerCase());
  }
  for (const [name, x, y, s] of [
    ["highlands", 371139, 8853322, 0.023],
    ["fields", 297520, 8858830, 0.023],
    ["planted", 298170, 8859080, 0.78],
    ["forest", 375539, 8850322, 0.48],
  ]) {
    await frame(s, x, y, 196, 155);
    await ready();
    await refined();
    await shot(name);
    if (name === "highlands") {
      assert.ok((await inkIn([180, 130, 32, 31])).summit > 40, "Missing summit symbol");
      await page.click("button[data-base=terrain]");
      await ready();
      await refined();
      await shot("terrain");
      await page.click("button[data-base=map]");
    }
  }
  assert.deepEqual(errors, []);
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.waitForFunction(
    () => document.querySelector("#surface").width === Math.round(innerWidth * devicePixelRatio)
  );
  await frame(0.006, 346000, 8850000, 720, 450);
  const created = await page.evaluate(() => window.sheets);
  await frame(0.006, 346300, 8850000, 720, 450);
  const extra = (await page.evaluate(() => window.sheets)) - created;
  assert.ok(extra < 10, "A small pan recreated " + extra + " previews");
  assert.deepEqual(errors, []);
  console.log("OK phone Explore, district, delayed street tile, return and landscape", tiles);
} finally {
  await browser.close();
}
