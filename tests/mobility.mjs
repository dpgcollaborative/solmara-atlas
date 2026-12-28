import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { gunzipSync } from "node:zlib";
import { runInNewContext } from "node:vm";

const folder = resolve(process.argv[2]);
const read = (f) => readFile(resolve(folder, f), "utf8");
const keys = ["ST-0904", "LC-040305-05", "ST-0905", "ST-0739", "ST-0516", "ST-0649"];
const code = await readFile(new URL("../scripts/mobility_view.js", import.meta.url), "utf8");
const costs = await readFile(new URL("../scripts/mobility_cost.js", import.meta.url), "utf8");
const Graph = runInNewContext(
  [await read("rules.js"), costs, code.split("// Browser controls")[0], "Graph"].join("\n"),
);
const data = async (k) =>
  JSON.parse(gunzipSync(Buffer.from((await read("places/" + k + ".js")).split('"')[1], "base64")));
if (process.argv[3] === "--unit") {
  for (const k of keys) {
    const d = await data(k),
      g = new Graph(d),
      a = d.doors.find((x) => x[1] === d.example)[0],
      b = d.targets[0][0];
    for (let mode = 0; mode < 2; mode++) {
      const route = g.plan(a, b, ...d.default, mode);
      assert.equal(route.status, d.comparison[mode][0]);
      assert.ok(
        route.status === 3 ? route.time === null : Math.abs(route.time - d.comparison[mode][1]) < 0.001,
      );
      assert.equal(route.parts[0].a, a);
      assert.equal(route.parts.at(-1).b, b);
      if (route.status === 3) assert.ok(route.parts.some((p) => p.status === 3));
      const reverse = g.plan(b, a, ...d.default, mode);
      assert.equal(reverse.status, route.status);
      if (route.status !== 3) assert.notEqual(route.time, reverse.time);
      assert.equal(g.plan(b, b, ...d.default, mode).time, 0);
    }
    console.log(k, "matches Python");
  }
} else {
  const { chromium } = await import(process.env.SOLMARA_PLAYWRIGHT);
  const browser = await chromium.launch({ headless: true });
  const errors = [];
  try {
    const page = await browser.newPage({ viewport: { width: 1376, height: 940 }, offline: true });
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("console", (e) => {
      if (e.type() === "error") errors.push(e.text());
    });
    page.on("request", (r) => {
      if (/^https?:/.test(r.url())) errors.push(r.url());
    });
    await page.goto(pathToFileURL(resolve(folder, "index.html")).href);
    for (const k of keys) {
      await page.selectOption("#place", k);
      await page.waitForFunction((k) => document.body.dataset.ready === k, k);
      const d = await data(k);
      for (const i of [0, 1]) {
        const button = page.locator("#option" + i);
        await button.click();
        assert.equal(Number(await button.getAttribute("data-status")), d.comparison[i][0]);
      }
      if (k === "ST-0904" || k === "LC-040305-05" || k === "ST-0516")
        await page.screenshot({ path: resolve(process.argv[3], k + ".png") });
      assert.match(await page.textContent("#doorid"), /to G2 network/);
      if (k === "ST-0904") assert.match(await page.textContent("#benefit"), /764/);
      await page.click("#works");
      await page.click("#links");
      await page.waitForSelector("#detail[open] td");
      await page.keyboard.press("Escape");
      if (d.flights.length) {
        await page.click("#stairs");
        await page.waitForSelector("#detail[open]");
        if (k === "ST-0904") await page.screenshot({ path: resolve(process.argv[3], "steps.png") });
        await page.keyboard.press("Escape");
      }
      await page.selectOption("#target", "1");
      await page.selectOption("#profile", "rest");
      await page.click('[data-weather="rain"]');
      await page.click("#reverse");
      await page.click("#fit");
      assert.equal(await page.locator("#reverse").getAttribute("aria-pressed"), "true");
    }
    await page.selectOption("#place", "ST-0516");
    await page.waitForFunction(() => document.body.dataset.ready === "ST-0516");
    await page.fill("#search", "D-0516-10749");
    await page.keyboard.press("Enter");
    await page.waitForFunction(() => location.hash.includes("D-0516-10749"));
    await page.reload();
    await page.waitForFunction(() => document.body.dataset.ready === "ST-0516");
    assert.match(await page.inputValue("#search"), /Community/);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.waitForTimeout(300);
    assert.ok(
      await page.evaluate(() =>
        window.endpointLabels.every(({ l, t, width, height }) =>
          [...document.querySelectorAll(".mapactions button:not([hidden]),.tools,#legend")].every(
            (el) => {
              const a = el.getBoundingClientRect(),
                b = document.querySelector("#scene").getBoundingClientRect();
              return (
                a.right <= b.left + l ||
                a.left >= b.left + l + width ||
                a.bottom <= b.top + t ||
                a.top >= b.top + t + height
              );
            },
          ),
        ),
      ),
    );
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
    await page.screenshot({ path: resolve(process.argv[3], "phone.png"), fullPage: true });
    assert.deepEqual(errors, []);
    console.log(
      "Six offline pilots, 12 comparisons, details, scenario switches, search, bookmarks and mobile passed",
    );
  } finally {
    await browser.close();
  }
}
