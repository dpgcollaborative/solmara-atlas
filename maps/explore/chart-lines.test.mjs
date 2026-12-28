import assert from "node:assert/strict";
import test from "node:test";
import { gzipSync } from "node:zlib";
import { readOverview } from "./atlas.mjs";
import { decodeLines, encodeLines } from "./chart-lines.mjs";

test("the standalone decoder accepts mixed legacy lines and centimetre deltas", () => {
  const overview = {
    roads: [
      {
        xy: [
          [345678.01, 8999999.99],
          [0, -0.01],
          [0, -0.01],
        ],
        type: "road",
      },
    ],
    fields: [{ xy: [[1, 2]] }],
    boundaries: [{ xy: [[3, 4]] }],
  };
  const expected = structuredClone(overview);
  assert.equal(encodeLines(overview), overview);
  assert.equal(typeof overview.roads[0].xy, "string");
  assert.deepEqual(overview.fields, expected.fields);
  assert.deepEqual(overview.boundaries, expected.boundaries);
  const legacy = {
    xy: [
      [1, 1],
      [2, 2],
    ],
  };
  overview.roads.push(legacy);
  expected.roads.push(structuredClone(legacy));
  const decode = Function("return " + decodeLines.toString())();
  assert.equal(decode(overview), overview);
  assert.deepEqual(overview, expected);
});

test("reject finer source precision instead of silently rounding", () => {
  assert.throws(() => encodeLines({ rivers: [{ xy: [[1.001, 2]] }] }), /centimetre/);
});

test("reject extra dimensions and incomplete coordinate pairs", () => {
  assert.throws(() => encodeLines({ rivers: [{ xy: [[1, 2, 3]] }] }), /2D/);
  assert.throws(() => decodeLines({ roads: [{ xy: "?" }] }), /Invalid chart line/);
});

test("the five national chart layers round-trip with at least 40% less gzip weight", () => {
  const { islands, contours, rivers, roads, lakes } = readOverview();
  const lines = { islands, contours, rivers, roads, lakes };
  const original = JSON.stringify(lines);
  const packed = JSON.stringify(encodeLines(lines));
  const before = gzipSync(original).length;
  const after = gzipSync(packed).length;
  assert.ok(after < before * 0.6, `${before} to ${after} bytes`);
  assert.deepEqual(decodeLines(JSON.parse(packed)), JSON.parse(original));
});
