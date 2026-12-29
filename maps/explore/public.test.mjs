import test from "node:test";
import { Script } from "node:vm";
import { createHash } from "node:crypto";
import { decodeLines } from "./chart-lines.mjs";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { gunzipSync, gzipSync } from "node:zlib";
import { assemble } from "./build.mjs";

test("the public builder loads without the offline research modules even in a full checkout", () => {
  execFileSync(
    process.execPath,
    [
      "--permission",
      "--allow-fs-read=./maps",
      "--input-type=module",
      "-e",
      'import "./maps/explore/public.mjs"',
    ],
    { cwd: new URL("../../", import.meta.url), stdio: "pipe" }
  );
});

test("street drawing and navigation compile together in each map edition", () => {
  for (const scope of ["public", "site", "portable"]) {
    const html = assemble("{}", scope, "edition");
    const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)];
    assert.ok(
      scripts.some(([, body]) => body.includes("resolveStreetCopies")),
      scope
    );
    for (const [, body] of scripts) new Script(body, { filename: scope + ".js" });
  }
});

test("the scale stands alone throughout the public and offline maps", () => {
  for (const scope of ["public", "site", "portable"]) {
    const html = assemble("{}", scope, "edition");
    assert.ok(
      !/fictional|fictitious|id="caption"|scenarioCaption|villageCaption|cityCaption/i.test(html),
      scope
    );
    assert.ok(html.includes('<span id="scale"></span>'));
    assert.ok(!html.includes("Illustrative service point"));
    assert.ok(html.includes("Approximate location"));
    assert.ok(html.includes("No mapped entrance."));
    assert.ok(html.includes('id="sources"'));
    assert.ok(!html.includes("All its people, places and services are simulated"));
  }
});

test("the public map has no workshop, personal story, scenario or legacy page entry", () => {
  const page = assemble('await readTile("overview")', "public", "web");
  for (const token of [
    'id="openDemos"',
    'id="demos"',
    "Choose a demo",
    "Halvi",
    "Nela",
    "Delmira",
    "Tellen",
    "shelter exercise",
    "H3 exercise",
    "stories.html",
    "journeys/index.html",
    "world/index.html",
    "maps/coverage.html",
    "Child Support Grant",
    "demo folder",
  ]) {
    assert.ok(!page.includes(token), token);
  }
  for (const token of ["Solmara Maps", "Hospital access", "Age 65+", "Explore Solmara", "Leaflet", "Azgaar"])
    assert.ok(page.includes(token), token);
});

test("the local Atlas still includes the two stories and workshop directory", () => {
  const local = assemble('await readTile("overview")', "site", "offline");
  for (const token of ['id="openDemos"', "Halvi’s ferry", "Nela’s registration", "journeys/index.html"])
    assert.ok(local.includes(token), token);
});

test("a packaged release offers one versioned QGIS download and no link in a map-only preview", async () => {
  const { publicFiles } = await import("./public.mjs");
  const archive = Buffer.from("sample QGIS release");
  const files = new Map(publicFiles(archive));
  assert.equal(files.get("data/solmara-qgis.zip"), archive);
  const html = files.get("index.html");
  assert.match(html, /<a [^>]*href="data\/solmara-qgis\.zip\?v=[a-f0-9]{16}"[^>]*download/);
  assert.equal(html.match(/data\/solmara-qgis\.zip/g).length, 1);
  assert.doesNotMatch(assemble('await readTile("overview")', "site"), /id="qgisDownload"/);
});

test("the public build contains only the map and its current tiles with no case data", async () => {
  const { publicFiles } = await import("./public.mjs");
  const files = new Map(publicFiles());
  assert.doesNotMatch(files.get("index.html"), /id="qgisDownload"/);
  assert.equal(
    [...files.keys()].filter(
      (f) =>
        !f.includes("/climate/") &&
        !f.includes("/street/") &&
        !f.includes("/history/") &&
        !f.includes("/detail-") &&
        f !== "maps-worker.js"
    ).length,
    418
  );
  for (const id of ["history", "projection", "coast", "storm"]) {
    assert.ok(files.get("maps/climate/" + id + ".js")?.startsWith('solmaraTile("climate-' + id + '"'));
  }
  assert.ok(files.has("maps/street/ST-0516-base.js"));
  assert.ok(files.has("maps/street/ST-0649-base.js"));
  const read = (file) => readFileSync(new URL("../tiles/" + file + ".js", import.meta.url), "utf8");
  const tile = (key) => "maps/tiles/" + key + ".js";
  const parse = (js) => JSON.parse("[" + js.trim().slice("solmaraTile(".length, -2) + "]");
  const [key, data, overviewEdition] = parse(files.get(tile("overview")));
  for (const district of ["0101", "0402", "0403"])
    assert.ok(files.has("maps/history/sites-" + district + ".js"));
  const [, original, edition] = parse(read("overview"));
  assert.equal(key, "overview");
  assert.match(data.capital.zones, /^[0-4.]+$/);
  assert.equal(
    new Set(data.capital.zones.replaceAll(".", "")).size,
    5,
    "Guide preview retains neighbourhood colours"
  );
  assert.notEqual(overviewEdition, "public-" + edition, "Discard cached overviews without a street index");
  assert.equal(overviewEdition, "public-v3-" + edition);
  assert.ok(files.get("maps-worker.js").includes("install"));
  for (const [file, source] of files)
    if (file.startsWith("maps/"))
      assert.ok(
        files.get("index.html").includes(createHash("sha256").update(source).digest("hex").slice(0, 16)),
        file
      );
  assert.ok(files.get("maps/history/timeline.js").includes("history-v1"));
  assert.notEqual(overviewEdition, edition);
  assert.ok(files.get("index.html").includes('const tileEdition = "' + edition + '"'));
  assert.ok(!("halvi" in data || "nela" in data || "walk" in data.capital || "shelter" in data.capital));
  assert.ok(!("k1" in data.versions));
  assert.ok(Buffer.from(data.overview, "base64").length < 2616770, "Stay within the original chart download");
  assert.ok(gzipSync(files.get(tile("overview"))).length < 550000);
  assert.deepEqual(data.villages.pyr.path.xy, original.halvi.dry.out[1].xy);
  const chart = JSON.parse(gunzipSync(Buffer.from(data.overview, "base64")));
  assert.equal(typeof chart.roads[0].xy, "string");
  const exact = JSON.parse(gunzipSync(Buffer.from(original.overview, "base64")));
  const fragment = (k) => {
    const [key, src, rev] = parse(files.get(tile("detail-" + k)));
    assert.equal(key, "detail-" + k);
    assert.equal(rev, overviewEdition);
    return JSON.parse(gunzipSync(Buffer.from(src, "base64")));
  };
  for (const k of ["water", "roads", "contours"]) Object.assign(chart, decodeLines(fragment(k)));
  chart.reach.roads = fragment("access");
  const sheets = new Map();
  for (const p of chart.places) {
    if (!sheets.has(p.districtId)) sheets.set(p.districtId, fragment("towns-" + p.districtId.slice(3)));
    p.print = sheets.get(p.districtId)[p.id];
  }
  assert.deepEqual(chart, exact);
  assert.equal(chart.places.length, 415);
  for (const key of ["addresses", ...chart.places.map((p) => p.id)]) {
    assert.ok(files.get(tile(key)) === read(key), "Mismatched map tile " + key);
  }
});
