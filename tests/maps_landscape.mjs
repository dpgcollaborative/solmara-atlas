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
  async function inkIn(rect, kind) {
    return page.evaluate(
      ([rect, kind]) => {
        const c = document.querySelector("#surface");
        const sample = new OffscreenCanvas(c.width, c.height).getContext("2d", { willReadFrequently: true });
        sample.drawImage(c, 0, 0);
        const data = sample.getImageData(...rect.map((x) => Math.round(x * devicePixelRatio))).data;
        let count = 0;
        for (let i = 0; i < data.length; i += 4) {
          const [r, g, b] = [data[i], data[i + 1], data[i + 2]];
          if (
            kind === "summit"
              ? r === 115 && g === 83 && b === 61
              : (r > 125 && r < 211 && r - g > 21 && g - b > 10) || (r === 217 && g === 192 && b === 163)
          )
            count++;
        }
        return count;
      },
      [rect, kind]
    );
  }
  await page.goto(url.href);
  await ready();
  await frame(0.055);
  await refined();
  await shot("navaro");
  const block = [18, 121, 152, 78];
  const roofs = await inkIn(block, "roofs");
  assert.ok(roofs > 700, "Phone Explore is missing Navaro's western roofs");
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
  const onHold = await inkIn(block, "roofs");
  assert.ok(onHold > 600, "Blank during a slow street request");
  await page.evaluate(() => window.releaseTile());
  await ready();
  assert.equal(await page.locator("body").getAttribute("data-detail"), "true");
  await shot("streets");
  const loaded = await inkIn(block, "roofs");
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
  assert.equal(await inkIn(block, "roofs"), roofs, "Warm and cold camera differ");
  assert.ok((await page.locator("body").getAttribute("data-towns")).includes("ST-0649"));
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
      assert.ok((await inkIn([180, 130, 32, 31], "summit")) > 40, "Missing summit symbol");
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
