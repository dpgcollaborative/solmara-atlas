import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync, gzipSync } from "node:zlib";
import { splitChart, restoreHeights } from "./progressive.mjs";
import { decodeLines } from "./chart-lines.mjs";
const data = JSON.parse(
  "[" + readFileSync(new URL("../tiles/overview.js", import.meta.url), "utf8").slice(12, -3) + "]"
)[1];
const decode = (s) => gunzipSync(Buffer.from(s, "base64"));
const original = JSON.parse(decode(data.overview));
const { starter, detail } = splitChart(structuredClone(original), data.dem, data.grid);
test("the first view is compact, complete at country scale, and excludes fine-grained town prints", () => {
  assert.ok(gzipSync(JSON.stringify(starter)).length < 540000);
  const chart = decodeLines(JSON.parse(decode(starter.overview)));
  assert.equal(chart.places.length, 415);
  assert.equal(chart.sites.length, 2393);
  assert.equal(starter.dem.width * starter.dem.step, 132000);
  assert.equal(starter.dem.height * starter.dem.step, 120000);
  assert.equal(decode(starter.grid).length, 2 * starter.dem.width * starter.dem.height);
  assert.ok(chart.places.every((p) => p.print[1] === null && p.print[4].length === 4));
  for (const name of ["islands", "lakes", "rivers", "boundaries", "roads"]) {
    assert.equal(chart[name].length, original[name].length);
    chart[name].forEach((f, i) => {
      assert.deepEqual(f.xy[0], original[name][i].xy[0]);
      assert.deepEqual(f.xy.at(-1), original[name][i].xy.at(-1));
    });
  }
});
test("contour coverage is conservative so the coastal plain can skip the mountain download", () => {
  assert.equal(starter.contourBounds.length, original.contours.length);
  for (const [i, f] of original.contours.entries()) {
    const [h, a, b, c, d] = starter.contourBounds[i];
    assert.equal(h, f.height);
    assert.ok(f.xy.every(([x, y]) => x >= a && x <= c && y >= b && y <= d));
  }
});
test("on-demand district sheets, transport, 100 m elevations and exact linework restore the source without drift", () => {
  const a = JSON.parse(decode(starter.overview));
  for (const p of a.places) p.print = detail["towns-" + p.districtId.slice(3)][p.id];
  for (const part of ["water", "roads", "contours"]) Object.assign(a, decodeLines(detail[part]));
  a.reach.roads = detail.access;
  assert.deepEqual(a, original);
  const raw = decode(detail.relief.grid);
  const heights = restoreHeights(new Int16Array(raw.buffer, raw.byteOffset, raw.length / 2));
  assert.deepEqual(Buffer.from(heights.buffer, heights.byteOffset, heights.byteLength), decode(data.grid));
  assert.deepEqual(detail.relief.dem, data.dem);
});
