import test from "node:test";
import assert from "node:assert/strict";
import { climateState, climateSnapshot, climateBand, climatePixel } from "./climate.mjs";

const view = (q) => climateState(new URLSearchParams(q));
const places = [
  { id: "A", districtId: "D", communeId: "C", residents: 10 },
  { id: "B", districtId: "D", communeId: "C", residents: 90 },
];

test("climate links constrain measures to the selected study and preserve explicit zero", () => {
  const clean = view("");
  assert.equal(clean.climate, "history");
  assert.deepEqual(view("climate=constructor&year=1980&month=13&metric=runoff&policy=none&sea=17"), clean);
  assert.equal(view("climate=storm&storm=0").storm, 0);
  assert.equal(view("climate=storm&storm=").storm, 14);
  assert.equal(view("climate=storm&metric=dry").metric, "hospital");
  assert.equal(view("climate=projection&metric=dry&pathway=ssp585&horizon=2080").metric, "dry");
  assert.equal(view("climate=normals&metric=temperature&month=12").month, 12);
});

test("year and month select the appropriate slice, with area and centre means kept distinct", () => {
  function series(n) {
    return {
      rain: Array.from({ length: 528 }, (_, i) => n + i),
      normalRain: Array(12).fill(n),
      temp: Array(528).fill(0).with(517, 29),
      normalTemp: Array(12).fill(20),
    };
  }
  const data = { places: { A: series(1), B: series(3) }, national: series(7) };
  const last = climateSnapshot(data, view("month=12"), places);
  assert.equal(last.national.value, 534);
  assert.equal(last.byId.get("D").value, 529);
  assert.equal(last.byId.get("C").baseline, 2);
  assert.equal(last.byId.get("A").value, 528);
  assert.equal(climateSnapshot(data, view("year=1981"), places).byId.get("A").value, 78);
  assert.equal(climateSnapshot(data, view("climate=normals"), places).byId.get("A").value, 12);
  const mean = climateSnapshot(data, view("metric=temperature"), places).national;
  assert.ok(Math.abs(mean.value - (29 * 29) / 366) < 1e-8);
  assert.equal(mean.baseline, 20);
});

test("season projections compare the matched model median to the distinct 1995–2014 baseline", () => {
  const record = {
    baseline: { dry: 340 },
    ssp585_2080: { dry: 290, dry_p10: 250, dry_p90: 345 },
  };
  const data = { places: { A: record, B: record }, national: record };
  const snapshot = climateSnapshot(
    data,
    view("climate=projection&metric=dry&pathway=ssp585&horizon=2080"),
    places
  );
  assert.equal(snapshot.national.value, 290);
  assert.equal(snapshot.national.baseline, 340);
  assert.deepEqual(snapshot.byId.get("A").spread, [250, 345]);
  assert.equal(snapshot.byId.get("D").spread, undefined);
});

test("coast totals use one cumulative level and raster masks preserve dry cells", () => {
  const record = { residents: [1, 2, 3], households: [1, 1, 2], services: [0, 0, 1] };
  const data = { levels: [25, 50, 100], places: { A: record, B: record }, national: record };
  const result = climateSnapshot(data, view("climate=coast&sea=50"), places);
  assert.equal(result.byId.get("D").value, 4);
  assert.equal(result.byId.get("D").households, 2);
  assert.equal(result.byId.get("D").services, 0);
  assert.ok(climatePixel(result, 2));
  for (const n of [0, 3, 255]) assert.equal(climatePixel(result, n), null);
});

test("a missing storm route counts all residents, never as zero minutes", () => {
  const data = {
    levels: [0, 14],
    places: {
      A: { expanded: [{ minutes: 55 }, { minutes: null, newly: true }] },
      B: { expanded: [{ minutes: 33 }, { minutes: 46 }] },
    },
    national: { expanded: [{ unreachable: 0 }, { unreachable: 10, paused: ["X"], crossings: 1 }] },
  };
  const result = climateSnapshot(data, view("climate=storm&policy=expanded"), places);
  assert.equal(result.byId.get("A").minutes, null);
  assert.equal(result.byId.get("B").minutes, 46);
  assert.equal(result.byId.get("C").value, 10);
  assert.equal(result.byId.get("C").newly, 10);
  assert.equal(result.national.value, 10);
  assert.deepEqual(result.national.paused, ["X"]);
  assert.notEqual(climateBand(result, 0), climateBand(result, 10));
});

test("only the unperturbed cyclone can use the runoff raster", () => {
  const record = { runoff: [45, 70] };
  const data = { levels: [0, 14], places: { A: record, B: record }, national: record };
  const cyclone = climateSnapshot(data, view("climate=storm&metric=runoff&storm=0"), places);
  assert.equal(cyclone.national.value, 45);
  assert.equal(climatePixel(cyclone, -1), null);
  assert.ok(climatePixel(cyclone, 0));
  const stronger = climateSnapshot(data, view("climate=storm&metric=runoff"), places);
  assert.equal(stronger.national.value, 70);
  assert.equal(climatePixel(stronger, 20), null);
});

test("comparison shading uses a difference in the original unit with a band around zero", () => {
  const record = { baseline: { temp: 19 }, ssp245_2040: { temp: 21, temp_p10: 20, temp_p90: 22 } };
  const data = { places: { A: record, B: record }, national: record };
  const result = climateSnapshot(data, view("climate=projection&metric=temperature&contrast=change"), places);
  assert.equal(result.byId.get("D").mapped, 2);
  assert.notEqual(climateBand(result, -2), climateBand(result, 2));
  assert.equal(view("climate=coast&contrast=change").contrast, "value");
});

import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";

test("the packaged C3 and Maps tiles reconcile all regional counts for each exposure and inspection rule", () => {
  function tile(path) {
    const source = readFileSync(new URL("../" + path + ".js", import.meta.url), "utf8").trim();
    const [, body] = JSON.parse("[" + source.slice("solmaraTile(".length, -2) + "]");
    return JSON.parse(gunzipSync(Buffer.from(body.overview ?? body, "base64")));
  }
  const atlas = tile("tiles/overview");
  const districts = atlas.regions.filter((r) => r.level === "district");
  const coast = tile("climate/coast"),
    storm = tile("climate/storm");
  function check(data, state, fields) {
    const v = climateSnapshot(data, view(state), atlas.places);
    for (const field of fields) {
      const total = districts.reduce((sum, d) => sum + v.byId.get(d.id)[field], 0);
      assert.equal(total, v.national[field], state + " " + field);
    }
    for (const r of atlas.regions) assert.ok(Number.isFinite(v.byId.get(r.id).mapped));
  }
  for (const level of coast.levels)
    check(coast, "climate=coast&sea=" + level, ["value", "services", "households"]);
  for (const policy of ["combined", "expanded"])
    for (const rain of storm.levels)
      check(storm, "climate=storm&storm=" + rain + "&policy=" + policy, ["value", "newly", "within60"]);
});

import { storyState, linkFor } from "./core.mjs";

test("storm rain survives sharing even though rain is the history default", () => {
  const rain = storyState("#explore/1?layer=climate&climate=storm&metric=rain&storm=0");
  assert.equal(rain.metric, "rain");
  assert.deepEqual(storyState(linkFor(rain)), rain);
});
