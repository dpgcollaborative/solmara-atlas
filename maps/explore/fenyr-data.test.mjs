import assert from "node:assert/strict";
import test from "node:test";
import { features, readOverview } from "./atlas.mjs";
import { readFenyr } from "./fenyr-data.mjs";

const chart = readOverview();
const village = readFenyr(chart, features);

test("Fenyr follows the trail, shared walk and gate all the way to Fenyr Primary", () => {
  const { id, xy, path, school, landmarks } = village;
  assert.equal(id, "ST-0901");
  assert.deepEqual(path.xy, [
    [358241.71, 8880755.34],
    [358232.57, 8880880.81],
    [358290, 8880885],
    [358335, 8880885],
    [358342.99, 8880887.06],
    [358344.78, 8880889.91],
  ]);
  assert.deepEqual(path.xy[0], xy);
  assert.deepEqual(path.xy.at(-2), school.gate);
  assert.deepEqual(path.xy.at(-1), school.xy);
  assert.ok(Math.abs(path.metres - 240) < 0.01);
  assert.equal(school.door, "D-0901-16561");
  assert.equal(school.building, "B-0901-16561");
  assert.equal(landmarks.find((s) => s.name === "The water stand").xy[0], 358312.77);
});

test("school demand is distinct from age counts and the nursing station has only a point", () => {
  const { school, nursing } = village;
  assert.deepEqual([school.id, school.age6_11, school.demand, school.secondary], ["SC-010", 207, 201, 0]);
  assert.deepEqual([school.mobile, school.power], ["offline", "solar-battery"]);
  assert.deepEqual(
    [nursing.id, nursing.door, nursing.position, nursing.mobile, nursing.water],
    ["HF-055", null, "point", "offline-radio", "rainwater"]
  );
  assert.deepEqual(nursing.xy, [358302.56, 8880719.19]);
  assert.doesNotMatch(JSON.stringify(village), /HH-|I1-MK|D-0901-10/);
  const sites = chart.sites.map((s) => (s.id === nursing.id ? { ...s, door: school.door } : s));
  assert.throws(() => readFenyr({ ...chart, sites }, features), /nursing/i);
});

test("R1 Fenyr walks to the first assumed bus stop match both published access rows", () => {
  const { pickup } = village;
  assert.deepEqual(
    [pickup.edition, pickup.profile, pickup.day, pickup.departure, pickup.status],
    ["2026.8-R1", "walk", 2, "05:30", "unknown"]
  );
  assert.deepEqual([pickup.label, pickup.line], ["Edva turn · B04/20", "B04"]);
  assert.equal(pickup.xy.length, 62);
  assert.deepEqual(pickup.xy[0].map(Math.round), [358242, 8880755]);
  assert.deepEqual(pickup.xy.at(-1).map(Math.round), [353089, 8890982]);
  assert.ok(Math.abs(pickup.metres - 13114.882047) < 1e-5);
  assert.ok(Math.abs(pickup.dry * 60 - 15737.858457) < 1e-5);
  assert.ok(Math.abs(pickup.rain * 60 - 23606.78768544) < 1e-5);
});
