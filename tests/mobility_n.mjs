import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { gunzipSync } from "node:zlib";
import { runInNewContext } from "node:vm";

const folder = resolve(process.argv[2]);
const read = (f) => readFile(resolve(folder, f), "utf8");
const keys = ["ST-0904", "LC-040305-05", "ST-0905", "ST-0739", "ST-0516", "ST-0649"];
const code = await readFile(new URL("../scripts/mobility_n_view.js", import.meta.url), "utf8");
const costs = await readFile(new URL("../scripts/mobility_cost.js", import.meta.url), "utf8");
const { Graph, findPlaces, flightFor, flightSection } = runInNewContext(
  [
    await read("rules.js"),
    costs,
    code.split("// Browser controls")[0],
    "({Graph, findPlaces, flightFor, flightSection})",
  ].join("\n"),
);
const data = async (k) =>
  JSON.parse(gunzipSync(Buffer.from((await read("places/" + k + ".js")).split('"')[1], "base64")));
const unit = process.argv[3] === "--unit";
const pilotsOnly = unit && folder === resolve("data/mobility");
const places = pilotsOnly
  ? []
  : JSON.parse(runInNewContext((await read("catalogue.js")) + "\nJSON.stringify(catalogue)"));
if (!pilotsOnly) {
  assert.equal(new Set(places.map((p) => p.key)).size, 415);
  assert.deepEqual(
    places
      .filter((p) => p.pilot)
      .map((p) => p.key)
      .sort(),
    [...keys].sort(),
  );
  assert.equal(
    places.reduce((n, p) => n + p.residents, 0),
    1318200,
  );
  assert.equal(
    places.reduce((n, p) => n + p.households, 0),
    313233,
  );
  assert.equal(
    places.reduce((n, p) => n + p.terraces, 0),
    26,
  );
  if (unit)
    for (const row of places) {
      assert.equal(findPlaces(places, row.key)[0].key, row.key);
      for (const q of [row.name, row.commune_name, row.district_name])
        assert.ok(findPlaces(places, q).includes(row));
    }
}
if (unit) {
  const rows = [
    { key: "ST-0107", name: "Véra Bay", commune_name: "South", district_name: "Wind", terraces: 4 },
    { key: "ST-0115", name: "Vera", commune_name: "West", district_name: "Rain", pilot: true },
  ];
  assert.equal(findPlaces(rows, "vera")[0], rows[1]);
  assert.equal(findPlaces(rows, "  SOUTH wind vera ")[0], rows[0]);
  assert.equal(findPlaces(rows, "ST0107")[0], rows[0]);
  assert.equal(findPlaces(rows, "", "terraces")[0], rows[0]);
  assert.equal(findPlaces(rows, "", "pilots")[0], rows[1]);
  assert.equal(findPlaces(rows, "missing").length, 0);
  const fixture = {
    nodes: [
      [0, 0, null],
      [1, 0, 4],
      [5, 0, 0],
      [6, 0, 1],
    ],
    edges: [
      [0, 1, "path", "X", 1, null, 1.2, 0, 1, 1, 0, 0, 0],
      [2, 3, "stairs", "Y", 2, 100, 1, 5, 1, 1, -1, 0, 0],
    ],
    flights: [
      [0, 1, "X", 2, 1.2, 0.3, 0.4, 0.1],
      [2, 3, "Y", 5, 1, 1, 0.2, 0],
    ],
  };
  const graph = new Graph(fixture);
  const disconnected = graph.plan(0, 2, "walk", "dry", 0);
  assert.equal(disconnected.status, 3);
  assert.equal(disconnected.time, null);
  assert.equal(disconnected.parts.length, 0);
  assert.equal(disconnected.length, null);
  const partial = graph.plan(0, 1, "walk", "dry", 0);
  assert.equal(partial.gain, null);
  assert.equal(partial.loss, null);
  assert.equal(partial.status, 2);
  assert.equal(flightFor(fixture, graph.plan(3, 2, "walk", "dry", 0), "Z"), 1);
  assert.equal(flightFor(fixture, disconnected, "Y"), 1);
  const section = flightSection(fixture, 1, 0);
  assert.match(section, /5 risers/);
  assert.match(section, /rail unknown/i);
  assert.doesNotMatch(section, /NaN|Infinity|landing at each end/);
  assert.doesNotMatch(flightSection(fixture, 0, 0), /NaN|Infinity/);
  const downhill = {
    nodes: [
      [0, 0, 2.38],
      [6, 0, 0],
    ],
    edges: [[0, 1, "stairs", "D-XX", 8.38, -39, 1, 14, 1, 1, 1, 0, 0]],
    flights: [[0, 1, "D-XX", 14, 1, 2.38, 0.3, 0.5, 0.9]],
  };
  const two = flightSection(downhill, 0, 0);
  assert.match(two, /0.90 m after 7 risers/);
  assert.match(two, /descends/);
  assert.match(two, /rail present/i);
  assert.doesNotMatch(two, /NaN|Infinity/);
  const entry = {
    nodes: [
      [0, 0, 1],
      [2, 0, 1.75],
      [3, 0, 1.75],
    ],
    edges: [
      [0, 1, "stairs", "ENTRY:D-XX", 2.75, 37.5, 1, 5, 1, 1, -1, 0, 0],
      [1, 2, "gate", "D-Z", 1, 0, 1, -1, 1, 1, -1, 0, 0],
    ],
    flights: [
      [1, 2, "D-S1", 2, 1, 0.3, 0.4, 0.1],
      [0, 1, "ENTRY:D-XX", 5, 1, 0.75, 0.3, 0.25],
    ],
  };
  const stairs = new Graph(entry);
  assert.equal(stairs.plan(1, 0, "chair", "dry", 0).status, 3);
  assert.equal(stairs.plan(1, 0, "rest", "dry", 0).status, 2);
  assert.equal(stairs.plan(1, 0, "walk", "dry", 0).status, 0);
  assert.equal(stairs.plan(1, 2, "chair", "dry", 0).status, 2);
  assert.equal(flightFor(entry, disconnected, "D-XX"), 1);
  assert.equal(flightFor(entry, disconnected, "D-S1"), 0);
  assert.match(flightSection(entry, 1, 0), /hypothetical raised entry/i);
  assert.doesNotMatch(flightSection(entry, 1, 0), /S1 exterior/);
  assert.match(flightSection(entry, 1, 0), /terrain/i);
  const approach = {
    key: "ST-0904",
    doors: [
      [0, "D-A"],
      [4, "D-B"],
      [5, "D-C"],
      [6, "D-D"],
    ],
    nodes: [
      [0, 0, 1],
      [1, 0, 1],
      [2, 0, 1],
      [3, 0, 1.04],
      [2, 1, 1.35],
      [2, 2, 1.5],
      [1, 1, 1],
    ],
    edges: [
      [1, 2, "gate", "D-A", 1, 0, 1, 0, 1, 0, 0, 0, 0],
      [0, 1, "gate", "D-A", 1, 0, 1, -1, 1, 0, 0, 0, 0],
      [2, 3, "path", "P", 1, 4, 1, 0, 1, 0, 0, 0, 0],
      [2, 4, "stairs", "ENTRY:D-B", 1.35, 35, 1, 2, 1, 0, -1, 0, 0],
      [5, 2, "stairs", "D-C", 2.5, -25, 1, 3, 1, 0, -1, 0, 0],
      [6, 2, "threshold", "D-D", 1, 0, 1, 1, 1, 0, 0, 0, 1],
      [6, 2, "entry", "D-D", 1, 0, 1, 0, 1, 0, 0, 0, 2],
    ],
    flights: [[2, 4, "ENTRY:D-B", 2, 1, 0.35, 0.3, 0.2]],
  };
  const checkGate = new Graph(approach);
  for (const [a, id] of approach.doors) {
    assert.equal(checkGate.gates.get(id), 2);
    assert.equal(checkGate.gateRoute(id, a, a, "chair", "dry", 0, false), null);
    const out = checkGate.gateRoute(id, a, 3, "chair", "dry", 0, false);
    const back = checkGate.gateRoute(id, a, 3, "chair", "dry", 0, true);
    assert.equal(out.status, 0);
    assert.equal(out.a, 2);
    assert.equal(back.b, 2);
    assert.notEqual(out.time, back.time);
    assert.ok(checkGate.plan(a, 3, "chair", "dry", 0).status >= 2);
  }
  assert.doesNotMatch(flightSection(approach, 0, 0), /side route/);
  let compared = 0;
  for (const k of pilotsOnly ? keys : places.map((p) => p.key)) {
    const d = await data(k),
      g = new Graph(d),
      a = d.doors.find((x) => x[1] === d.example)[0],
      b = d.targets[0][0];
    assert.equal(g.gates.size, d.doors.length, k);
    for (const [node, id] of d.doors) {
      assert.ok(Number.isInteger(g.gates.get(id)), id);
      assert.notEqual(g.gates.get(id), node, id);
    }
    for (let mode = 0; mode < 2; mode++) {
      const route = g.plan(a, b, ...d.default, mode);
      assert.equal(route.status, d.comparison[mode][0], k);
      assert.ok(
        route.status === 3
          ? route.time === null
          : Math.abs(route.time - d.comparison[mode][1]) < 0.001,
      );
      if (route.parts.length) {
        assert.equal(route.parts[0].a, a);
        assert.equal(route.parts.at(-1).b, b);
        if (route.status === 3) assert.ok(route.parts.some((p) => p.status === 3));
      } else assert.ok(a === b || route.status === 3);
      const reverse = g.plan(b, a, ...d.default, mode);
      assert.equal(reverse.status, route.status);
      assert.equal(g.plan(b, b, ...d.default, mode).time, 0);
      compared++;
    }
    for (const i of d.flights.keys())
      assert.doesNotMatch(flightSection(d, i, 0), /NaN|Infinity|undefined/);
  }
  console.log(
    compared,
    "opening comparisons match Python. Search, gaps, missing heights and steps passed.",
  );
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
    const ready = (k) => page.waitForFunction((k) => document.body.dataset.ready === k, k);
    await ready(keys[0]);
    assert.equal(await page.locator("#place option").count(), 415);
    await page.click("#browse");
    await page.click('[data-filter="pilots"]');
    assert.equal(await page.locator("#matches button").count(), 6);
    await page.fill("#find", "ZZZZZZZ");
    assert.match(await page.textContent("#found"), /No matches/);
    await page.fill("#find", "");
    await page.click('[data-filter="terraces"]');
    assert.equal(
      await page.locator("#matches button").count(),
      places.filter((p) => p.terraces).length,
    );
    await page.screenshot({ path: resolve(process.argv[3], "places.png") });
    await page.fill("#find", "ST0107");
    await page.keyboard.press("Enter");
    await ready("ST-0107");
    assert.equal(await page.isVisible("#finder"), false);
    await page.fill("#search", "D-0107-106119");
    await page.keyboard.press("Enter");
    await page.click("#stairs");
    assert.match(await page.textContent("#section"), /12 risers/);
    assert.match(await page.inputValue("#flight"), /^\d+$/);
    const terracePlace = await data("ST-0107");
    const s1 = terracePlace.flights.findIndex((f) => f[2] === "D-0107-105520");
    assert.ok(s1 >= 0);
    await page.selectOption("#flight", String(s1));
    assert.match(await page.textContent("#section"), /8 risers/);
    assert.match(await page.textContent("#section"), /S1 exterior/);
    await page.screenshot({ path: resolve(process.argv[3], "terrace.png") });
    const steppedDoor = await page.getAttribute("#try-door", "data-door");
    assert.match(steppedDoor, /^D-0107-/);
    await page.click("#try-door");
    assert.ok((await page.textContent("#doorid")).includes(steppedDoor));
    await page.click("#stairs");
    await page.click("#locate");
    await page.click("#works");
    await page.click("#guide");
    assert.match(await page.textContent("#copy"), /MOBILITY-NATIONAL.md/);
    await page.keyboard.press("Escape");
    let raised;
    for (const p of places.filter((p) => !p.pilot)) {
      const { flights } = await data(p.key);
      const i = flights.findIndex((f) => f[2].startsWith("ENTRY:"));
      if (i < 0) continue;
      raised = { key: p.key, i, id: flights[i][2].slice(6) };
      break;
    }
    assert.ok(raised);
    await page.selectOption("#place", raised.key);
    await ready(raised.key);
    await page.click("#stairs");
    await page.selectOption("#flight", String(raised.i));
    assert.match(await page.textContent("#section"), /hypothetical raised entry/i);
    assert.equal(await page.getAttribute("#try-door", "data-door"), raised.id);
    await page.click("#try-door");
    assert.ok((await page.textContent("#doorid")).includes(raised.id));
    await page.click("#stairs");
    assert.equal(await page.inputValue("#flight"), String(raised.i));
    await page.keyboard.press("Escape");
    const other = places.find((p) => !p.pilot && !p.terraces);
    await page.click("#browse");
    await page.fill("#find", other.key);
    await page.keyboard.press("Enter");
    await ready(other.key);
    assert.doesNotMatch(await page.textContent("#legend"), /Work site/);
    assert.match(
      await page.textContent("#total"),
      new RegExp(other.residents.toLocaleString("en-US")),
    );
    await page.evaluate(() => {
      graph = new Graph({ nodes: d.nodes, edges: [] });
      recompute();
    });
    assert.match(await page.textContent("#issue"), /No mapped connection/);
    assert.equal(await page.isVisible("#links"), false);
    assert.equal(await page.isVisible("#focus"), false);
    assert.equal(await page.isVisible("#elevation"), false);
    assert.equal(await page.textContent("#metrics"), "");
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
      if (k === "ST-0904") {
        assert.match(await page.textContent("#benefit"), /No change in resolved/);
        assert.match(await page.textContent("#doorid"), /entry steps unknown/i);
        await page.click("#gate");
        assert.match(await page.textContent("#copy"), /From gate/);
        assert.match(await page.textContent("#copy"), /raised entry/i);
        assert.equal(await page.locator("#gate-comparison td").count(), 4);
        await page.screenshot({ path: resolve(process.argv[3], "gate.png") });
        await page.keyboard.press("Escape");
        await page.click("#reverse");
        await page.click("#gate");
        assert.match(await page.textContent("#copy"), /To gate/);
        await page.keyboard.press("Escape");
        await page.click("#reverse");
      }
      await page.click("#works");
      assert.match(await page.textContent("#legend"), /Work site/);
      await page.click("#fit");
      assert.doesNotMatch(await page.textContent("#legend"), /Work site/);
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
    await page.fill("#search", "D-0516-10966");
    await page.keyboard.press("Enter");
    assert.match(await page.textContent("#doorid"), /bridge approach/i);
    for (const mode of [0, 1]) {
      const score = await page.getAttribute("#option" + mode, "data-status");
      assert.ok(Number(score) >= 2);
    }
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
    await page.click("#browse");
    await page.fill("#find", other.district_name);
    assert.ok(await page.locator("#matches button").count());
    assert.equal(
      await page.evaluate(
        () =>
          document.querySelector("#finder").scrollWidth <=
          document.querySelector("#finder").clientWidth,
      ),
      true,
    );
    await page.screenshot({ path: resolve(process.argv[3], "phone-search.png") });
    assert.deepEqual(errors, []);
    console.log(
      "National search, S1 steps, missing connections, six pilots, scenarios, bookmarks and mobile passed",
    );
  } finally {
    await browser.close();
  }
}
