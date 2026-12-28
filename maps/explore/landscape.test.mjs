import { previewParks } from "./parks.mjs";
import test from "node:test";
import assert from "node:assert/strict";
import { landCover, peaks } from "./atlas.mjs";
import { groundModel, fieldGroup, printOpacity } from "./landscape.mjs";

test("the land mask keeps source classes, with the same metre frame as the relief", () => {
  const { grid, ...meta } = landCover();
  assert.deepEqual(meta, { left: 280000, top: 8910000, width: 330, height: 300, step: 400 });
  assert.equal(grid.length, 330 * 300);
  assert.match(grid, /^[0-6]+$/);
  for (const [code, n] of [0, 91, 615, 284, 20064, 25741, 895].entries())
    if (code) assert.equal(grid.split(String(code)).length - 1, n);
  assert.deepEqual(
    peaks()
      .map((p) => p[2])
      .sort(),
    [2410, 2470, 3000]
  );
});

test("woodland, rock and open land stay distinct and shorelines cannot cast a cliff", () => {
  const dem = { width: 64, height: 64, left: 0, top: 6400, step: 100 };
  const h = new Int16Array(64 * 64).fill(60);
  for (let y = 0; y < 64; y++) h[y * 64] = -9999;
  const mask = { ...dem, width: 16, height: 16, step: 400, grid: "5555544444466666".repeat(16) };
  const model = groundModel(dem, h, mask);
  assert.equal(model.light[32 * 64 + 1], 0);
  assert.ok(model.wood[32 * 64 + 10] > 230);
  const city = groundModel(dem, h, mask, [{ blocks: [[900, 3000, 350]] }]);
  assert.ok(city.wood[32 * 64 + 10] < 45, "Occupied blocks should break the woodland tint");
  assert.equal(model.wood[32 * 64 + 31], 0);
  assert.ok(model.rock[32 * 64 + 55] > 230);
  assert.equal(model.rock[32 * 64 + 10], 0);
});

test("field boundaries stay fixed across zooms and subdivisions can follow the slope", () => {
  const a = fieldGroup(304, 405, 1);
  assert.deepEqual(a, fieldGroup(304, 405, 1));
  assert.notDeepEqual(a, fieldGroup(305, 405, 1));
  assert.ok(a.length >= 4);
  assert.ok(a.every(({ xy, tone }) => xy.length >= 4 && tone >= 0 && tone < 6));
  assert.notDeepEqual(a, fieldGroup(304, 405, 0));
});

test("a missing street tile never clears a visible town", () => {
  assert.equal(printOpacity(0.003, false, false), 0);
  for (const s of [0.019, 0.055, 0.114, 0.117, 0.26, 1]) assert.equal(printOpacity(s, false, false), 1);
  assert.equal(printOpacity(0.055, true, false), 1);
  assert.equal(printOpacity(0.18, true, true), 0);
});

test("preview parks use viable curves even with repeated six metre coordinates", () => {
  const shape = [0, 0, 0, 0, 60, 0, 60, 78, 0, 60, 0, 0];
  const [grove] = previewParks([shape, [12, 12, 12, 12]]);
  assert.ok(grove.lawn.flat().every(Number.isFinite));
  assert.ok(grove.groves.length > 0);
  assert.equal(previewParks([[12, 12, 12, 12]]).length, 0);
});
