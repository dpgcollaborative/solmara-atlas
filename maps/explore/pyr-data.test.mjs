import test from "node:test";
import assert from "node:assert/strict";
import { features, readOverview } from "./atlas.mjs";
import { readHalvi } from "./halvi.mjs";
import { readPyr } from "./pyr-data.mjs";

const chart = readOverview();
const halvi = readHalvi();
const pyr = readPyr(chart, features, halvi);

test("Pyr covers eight settlements, with registration estimates for the entire commune", () => {
  const { name, places, people, households, older, births, registeredByOne, missedByOne } = pyr.island;
  assert.equal(name, "Pyr");
  assert.deepEqual(places, [...Array.from({ length: 7 }, (_, i) => "LC-030310-0" + (i + 1)), "ST-0739"]);
  assert.deepEqual(
    [people, households, older, births, registeredByOne, missedByOne],
    [10218, 2044, 561, 224, 179, 45]
  );
  assert.equal(pyr.id, "ST-0739");
  assert.equal(chart.places.find((p) => p.id === pyr.id).residents, 3780);
});

test("only four authored service entrances are shown, with no household records", () => {
  assert.deepEqual(
    [pyr.school, pyr.nursing, pyr.civil, pyr.identity].map((s) => [s.id, s.door, s.xy]),
    [
      ["SC-005", "D-0739-16231", [402133.17, 8802248.23]],
      ["HF-012", "D-0739-16477", [402658.57, 8802087.05]],
      ["PS-008", "D-0739-16358", [402406.57, 8802137.76]],
      ["ID-004", "D-0739-16399", [402503, 8802051.86]],
    ]
  );
  assert.equal(pyr.school.services, "Primary and lower secondary classes");
  assert.equal(pyr.nursing.label, "2 Landing Road");
  assert.equal(pyr.identity.label, "1 Landing Road");
  assert.doesNotMatch(JSON.stringify(pyr), /HH-|water stand|I1-|D-0739-16230/);
});

test("the ferry uses the shore end of the A4 deck in both seasons", () => {
  assert.deepEqual(pyr.jetty.xy, [407441.66, 8803489.87]);
  assert.deepEqual(pyr.jetty.tip, [407470.74, 8803476.51]);
  const changed = structuredClone(halvi);
  changed.rain.out[2].xy[0][0] += 1;
  assert.throws(() => readPyr(chart, features, changed), /Pyr ferry/);
});

test("a service that loses its mapped entrance fails the build", () => {
  for (const change of [{ door: null }, { xy: [402503, 8802051.86] }, { source: "scenario" }]) {
    const sites = chart.sites.map((s) => (s.id === "HF-012" ? { ...s, ...change } : s));
    assert.throws(() => readPyr({ ...chart, sites }, features, halvi), /HF-012/);
  }
});
